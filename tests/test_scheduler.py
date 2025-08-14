"""
Comprehensive test suite for EventLogScheduler
Tests scheduling logic, timing, error handling, job execution, and retry logic
"""
import pytest
import asyncio
from unittest.mock import Mock, AsyncMock, patch, MagicMock
from datetime import datetime, timedelta
from apscheduler.schedulers.asyncio import AsyncIOScheduler
import structlog
from typing import List

from src.collector.scheduler import EventLogScheduler
from src.models.event_log import EventLogRaw
from src.models.api_call import ApiCall
from tests.fixtures.sample_data import create_sample_api_calls, create_sample_event_log_files


class TestEventLogScheduler:
    """Test suite for EventLogScheduler functionality"""

    @pytest.fixture
    def mock_settings(self):
        """Mock settings for testing"""
        with patch('src.collector.scheduler.settings') as mock:
            mock.test_mode = True
            mock.sf_username = 'test@example.com'
            mock.sf_password = 'password'
            mock.sf_token = 'token123'
            mock.sf_domain = 'test'
            mock.batch_size = 100
            yield mock

    @pytest.fixture
    def mock_data_processor(self):
        """Mock DataProcessor"""
        mock = AsyncMock()
        mock.create_pool = AsyncMock()
        mock.ensure_database_schema = AsyncMock()
        mock.start_processing_run = AsyncMock(return_value='test-run-id')
        mock.complete_processing_run = AsyncMock()
        mock.store_event_log_record = AsyncMock(return_value=True)
        mock.bulk_insert_api_calls = AsyncMock()
        mock.update_event_log_status = AsyncMock()
        mock.refresh_metrics_view = AsyncMock()
        mock.cleanup_old_data = AsyncMock()
        mock.close = AsyncMock()
        return mock

    @pytest.fixture
    def mock_metrics_exporter(self):
        """Mock ApiMetricsExporter"""
        mock = AsyncMock()
        mock.record_api_call_real_time = AsyncMock()
        mock.update_metrics_from_database = AsyncMock()
        mock.start_periodic_update = AsyncMock()
        return mock

    @pytest.fixture
    def scheduler(self, mock_settings):
        """Create scheduler instance for testing"""
        return EventLogScheduler()

    def test_scheduler_initialization(self, scheduler):
        """Test scheduler initialization"""
        assert scheduler.scheduler is not None
        assert isinstance(scheduler.scheduler, AsyncIOScheduler)
        assert scheduler.sf_client is None
        assert scheduler.data_processor is None
        assert scheduler.metrics_exporter is None
        assert scheduler.is_running is False
        assert scheduler.current_run_id is None

    def test_scheduler_configuration(self, scheduler):
        """Test scheduler job defaults configuration"""
        job_defaults = scheduler.scheduler._job_defaults
        assert job_defaults['coalesce'] is True
        assert job_defaults['max_instances'] == 1
        assert job_defaults['misfire_grace_time'] == 3600

    @pytest.mark.asyncio
    async def test_initialize_success(self, scheduler, mock_data_processor, mock_metrics_exporter):
        """Test successful scheduler initialization"""
        with patch.object(scheduler, '_init_salesforce_client') as mock_sf_init, \
             patch('src.collector.scheduler.DataProcessor', return_value=mock_data_processor), \
             patch('src.collector.scheduler.ApiMetricsExporter', return_value=mock_metrics_exporter), \
             patch.object(scheduler, '_schedule_jobs') as mock_schedule:
            
            await scheduler.initialize()
            
            mock_sf_init.assert_called_once()
            mock_data_processor.create_pool.assert_called_once()
            mock_data_processor.ensure_database_schema.assert_called_once()
            mock_schedule.assert_called_once()
            assert scheduler.data_processor == mock_data_processor
            assert scheduler.metrics_exporter == mock_metrics_exporter

    @pytest.mark.asyncio
    async def test_initialize_failure(self, scheduler):
        """Test scheduler initialization failure"""
        with patch.object(scheduler, '_init_salesforce_client', side_effect=Exception("Init failed")):
            with pytest.raises(Exception, match="Init failed"):
                await scheduler.initialize()

    @pytest.mark.asyncio
    async def test_init_salesforce_client_test_mode(self, scheduler, mock_settings):
        """Test Salesforce client initialization in test mode"""
        await scheduler._init_salesforce_client()
        assert scheduler.sf_client is None

    @pytest.mark.asyncio
    async def test_init_salesforce_client_production(self, scheduler, mock_settings):
        """Test Salesforce client initialization in production"""
        mock_settings.test_mode = False
        
        with patch('src.collector.scheduler.Salesforce') as mock_sf:
            mock_sf_instance = Mock()
            mock_sf.return_value = mock_sf_instance
            mock_sf_instance.sf_instance = 'test.salesforce.com'
            
            await scheduler._init_salesforce_client()
            
            mock_sf.assert_called_once_with(
                username=mock_settings.sf_username,
                password=mock_settings.sf_password,
                security_token=mock_settings.sf_token,
                domain=mock_settings.sf_domain
            )
            assert scheduler.sf_client == mock_sf_instance

    @pytest.mark.asyncio
    async def test_init_salesforce_client_failure(self, scheduler, mock_settings):
        """Test Salesforce client initialization failure"""
        mock_settings.test_mode = False
        
        with patch('src.collector.scheduler.Salesforce', side_effect=Exception("Connection failed")):
            with pytest.raises(Exception, match="Connection failed"):
                await scheduler._init_salesforce_client()

    def test_schedule_jobs(self, scheduler):
        """Test job scheduling setup"""
        scheduler._schedule_jobs()
        
        jobs = scheduler.scheduler.get_jobs()
        job_ids = [job.id for job in jobs]
        
        assert 'daily_event_log_collection' in job_ids
        assert 'metrics_refresh' in job_ids
        assert 'materialized_view_refresh' in job_ids
        assert 'weekly_cleanup' in job_ids

    def test_schedule_jobs_cron_triggers(self, scheduler):
        """Test that jobs have correct cron triggers"""
        scheduler._schedule_jobs()
        
        jobs = {job.id: job for job in scheduler.scheduler.get_jobs()}
        
        # Daily collection at 2 AM
        daily_job = jobs['daily_event_log_collection']
        assert str(daily_job.trigger).find('hour=2') != -1
        assert str(daily_job.trigger).find('minute=0') != -1
        
        # Metrics refresh every 5 minutes
        metrics_job = jobs['metrics_refresh']
        assert 'minute=*/5' in str(metrics_job.trigger) or 'minute=[0,5,10,15,20,25,30,35,40,45,50,55]' in str(metrics_job.trigger)
        
        # Materialized view refresh hourly
        mv_job = jobs['materialized_view_refresh']
        assert 'minute=0' in str(mv_job.trigger)
        
        # Weekly cleanup on Sunday at 3 AM
        cleanup_job = jobs['weekly_cleanup']
        assert 'day_of_week=6' in str(cleanup_job.trigger)
        assert 'hour=3' in str(cleanup_job.trigger)

    @pytest.mark.asyncio
    async def test_get_event_logs_from_salesforce_test_mode(self, scheduler, mock_settings):
        """Test event log retrieval in test mode"""
        with patch.object(scheduler, '_generate_test_event_logs') as mock_gen:
            mock_event_logs = [Mock(spec=EventLogRaw), Mock(spec=EventLogRaw)]
            mock_gen.return_value = mock_event_logs
            
            result = await scheduler._get_event_logs_from_salesforce()
            
            mock_gen.assert_called_once()
            assert result == mock_event_logs

    @pytest.mark.asyncio
    async def test_get_event_logs_from_salesforce_production_success(self, scheduler, mock_settings):
        """Test event log retrieval in production mode - success"""
        mock_settings.test_mode = False
        scheduler.sf_client = Mock()
        
        mock_sf_response = {
            'records': [
                {
                    'Id': 'test-id-1',
                    'EventType': 'RestApi',
                    'LogDate': '2025-08-13T12:00:00.000Z',
                    'LogFile': '/test/path/1',
                    'LogFileLength': 1000,
                    'CreatedDate': '2025-08-13T13:00:00.000Z'
                }
            ]
        }
        scheduler.sf_client.query.return_value = mock_sf_response
        
        result = await scheduler._get_event_logs_from_salesforce()
        
        assert len(result) == 1
        assert result[0].id == 'test-id-1'
        assert result[0].event_type == 'RestApi'
        scheduler.sf_client.query.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_event_logs_from_salesforce_production_failure(self, scheduler, mock_settings):
        """Test event log retrieval in production mode - failure"""
        mock_settings.test_mode = False
        scheduler.sf_client = Mock()
        scheduler.sf_client.query.side_effect = Exception("Query failed")
        
        result = await scheduler._get_event_logs_from_salesforce()
        
        assert result == []

    def test_generate_test_event_logs(self, scheduler):
        """Test test event log generation"""
        test_logs = scheduler._generate_test_event_logs()
        
        assert len(test_logs) == 4  # 2 types × 2 files each
        assert all(isinstance(log, EventLogRaw) for log in test_logs)
        assert sum(1 for log in test_logs if log.event_type == 'RestApi') == 2
        assert sum(1 for log in test_logs if log.event_type == 'API') == 2

    @pytest.mark.asyncio
    async def test_download_event_log_content_test_mode(self, scheduler, mock_settings):
        """Test event log content download in test mode"""
        event_log = EventLogRaw(
            id='test-id',
            event_type='RestApi',
            log_date=datetime.utcnow(),
            log_file='/test/path',
            file_size=1000,
            created_date=datetime.utcnow()
        )
        
        with patch.object(scheduler, '_generate_test_csv_content') as mock_gen:
            mock_gen.return_value = b'test content'
            
            result = await scheduler._download_event_log_content(event_log)
            
            assert result == b'test content'
            mock_gen.assert_called_once_with('RestApi')

    @pytest.mark.asyncio
    async def test_download_event_log_content_production_servlet_success(self, scheduler, mock_settings):
        """Test event log content download via servlet - success"""
        mock_settings.test_mode = False
        scheduler.sf_client = Mock()
        scheduler.sf_client.sf_instance = 'test.salesforce.com'
        scheduler.sf_client.session_id = 'test-session-id'
        
        event_log = EventLogRaw(
            id='test-id',
            event_type='RestApi',
            log_date=datetime.utcnow(),
            log_file='/test/path',
            file_size=1000,
            created_date=datetime.utcnow()
        )
        
        with patch.object(scheduler, '_download_via_servlet') as mock_servlet, \
             patch.object(scheduler, '_download_via_rest_api') as mock_rest:
            mock_servlet.return_value = b'servlet content'
            
            result = await scheduler._download_event_log_content(event_log)
            
            assert result == b'servlet content'
            mock_servlet.assert_called_once_with('test-id')
            mock_rest.assert_not_called()

    @pytest.mark.asyncio
    async def test_download_event_log_content_production_fallback_to_rest(self, scheduler, mock_settings):
        """Test event log content download fallback to REST API"""
        mock_settings.test_mode = False
        scheduler.sf_client = Mock()
        
        event_log = EventLogRaw(
            id='test-id',
            event_type='RestApi',
            log_date=datetime.utcnow(),
            log_file='/test/path',
            file_size=1000,
            created_date=datetime.utcnow()
        )
        
        with patch.object(scheduler, '_download_via_servlet') as mock_servlet, \
             patch.object(scheduler, '_download_via_rest_api') as mock_rest:
            mock_servlet.return_value = None
            mock_rest.return_value = b'rest content'
            
            result = await scheduler._download_event_log_content(event_log)
            
            assert result == b'rest content'
            mock_servlet.assert_called_once_with('test-id')
            mock_rest.assert_called_once_with('/test/path')

    @pytest.mark.asyncio
    async def test_download_via_servlet_success(self, scheduler, mock_settings):
        """Test successful servlet download"""
        mock_settings.test_mode = False
        scheduler.sf_client = Mock()
        scheduler.sf_client.sf_instance = 'test.salesforce.com'
        scheduler.sf_client.session_id = 'test-session-id'
        
        with patch('src.collector.scheduler.requests.get') as mock_get:
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.content = b'servlet content'
            mock_get.return_value = mock_response
            
            result = await scheduler._download_via_servlet('test-id')
            
            assert result == b'servlet content'
            mock_get.assert_called_once()
            
            # Verify correct URL and headers
            call_args = mock_get.call_args
            assert 'test.salesforce.com' in call_args[0][0]
            assert 'file=test-id' in call_args[0][0]
            assert call_args[1]['headers']['Authorization'] == 'Bearer test-session-id'

    @pytest.mark.asyncio
    async def test_download_via_servlet_failure(self, scheduler, mock_settings):
        """Test servlet download failure"""
        mock_settings.test_mode = False
        scheduler.sf_client = Mock()
        scheduler.sf_client.sf_instance = 'test.salesforce.com'
        scheduler.sf_client.session_id = 'test-session-id'
        
        with patch('src.collector.scheduler.requests.get') as mock_get:
            mock_response = Mock()
            mock_response.status_code = 404
            mock_get.return_value = mock_response
            
            result = await scheduler._download_via_servlet('test-id')
            
            assert result is None

    @pytest.mark.asyncio
    async def test_download_via_rest_api_success(self, scheduler, mock_settings):
        """Test successful REST API download"""
        mock_settings.test_mode = False
        scheduler.sf_client = Mock()
        scheduler.sf_client.sf_instance = 'test.salesforce.com'
        scheduler.sf_client.session_id = 'test-session-id'
        
        with patch('src.collector.scheduler.requests.get') as mock_get:
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.content = b'rest api content'
            mock_get.return_value = mock_response
            
            result = await scheduler._download_via_rest_api('/test/path')
            
            assert result == b'rest api content'
            mock_get.assert_called_once()
            
            # Verify correct URL
            call_args = mock_get.call_args
            assert call_args[0][0] == 'https://test.salesforce.com/test/path'

    @pytest.mark.asyncio
    async def test_download_via_rest_api_failure(self, scheduler, mock_settings):
        """Test REST API download failure"""
        mock_settings.test_mode = False
        scheduler.sf_client = Mock()
        scheduler.sf_client.sf_instance = 'test.salesforce.com'
        scheduler.sf_client.session_id = 'test-session-id'
        
        with patch('src.collector.scheduler.requests.get') as mock_get:
            mock_response = Mock()
            mock_response.status_code = 500
            mock_get.return_value = mock_response
            
            result = await scheduler._download_via_rest_api('/test/path')
            
            assert result is None

    def test_generate_test_csv_content_restapi(self, scheduler):
        """Test test CSV content generation for RestApi"""
        content = scheduler._generate_test_csv_content('RestApi')
        
        assert isinstance(content, bytes)
        content_str = content.decode('utf-8')
        assert 'EVENT_TYPE,TIMESTAMP,REQUEST_ID' in content_str
        assert 'RestApi,' in content_str

    def test_generate_test_csv_content_api(self, scheduler):
        """Test test CSV content generation for API"""
        content = scheduler._generate_test_csv_content('API')
        
        assert isinstance(content, bytes)
        content_str = content.decode('utf-8')
        assert 'EVENT_TYPE,TIMESTAMP,REQUEST_ID' in content_str
        assert 'API,' in content_str

    @pytest.mark.asyncio
    async def test_parse_event_log_content_success(self, scheduler):
        """Test successful event log content parsing"""
        test_content = b'EVENT_TYPE,TIMESTAMP,REQUEST_ID\\nRestApi,20250813123215.543,test-request-id'
        
        with patch('src.collector.scheduler.EventLogParser') as mock_parser_class:
            mock_parser = Mock()
            mock_parser_class.return_value = mock_parser
            mock_api_calls = create_sample_api_calls(count=2)
            mock_parser.parse_csv_content.return_value = mock_api_calls
            
            result = await scheduler._parse_event_log_content(test_content, 'test-elf-id', 'RestApi')
            
            assert result == mock_api_calls
            mock_parser.parse_csv_content.assert_called_once_with(test_content, 'test-elf-id', 'RestApi')

    @pytest.mark.asyncio
    async def test_parse_event_log_content_failure(self, scheduler):
        """Test event log content parsing failure"""
        test_content = b'invalid content'
        
        with patch('src.collector.scheduler.EventLogParser') as mock_parser_class:
            mock_parser = Mock()
            mock_parser_class.return_value = mock_parser
            mock_parser.parse_csv_content.side_effect = Exception("Parse error")
            
            result = await scheduler._parse_event_log_content(test_content, 'test-elf-id', 'RestApi')
            
            assert result == []

    @pytest.mark.asyncio
    async def test_metrics_refresh_job_success(self, scheduler):
        """Test successful metrics refresh job"""
        scheduler.metrics_exporter = AsyncMock()
        
        await scheduler.metrics_refresh_job()
        
        scheduler.metrics_exporter.update_metrics_from_database.assert_called_once()

    @pytest.mark.asyncio
    async def test_metrics_refresh_job_failure(self, scheduler):
        """Test metrics refresh job failure"""
        scheduler.metrics_exporter = AsyncMock()
        scheduler.metrics_exporter.update_metrics_from_database.side_effect = Exception("Metrics error")
        
        # Should not raise exception
        await scheduler.metrics_refresh_job()
        
        scheduler.metrics_exporter.update_metrics_from_database.assert_called_once()

    @pytest.mark.asyncio
    async def test_materialized_view_refresh_job_success(self, scheduler):
        """Test successful materialized view refresh job"""
        scheduler.data_processor = AsyncMock()
        
        await scheduler.materialized_view_refresh_job()
        
        scheduler.data_processor.refresh_metrics_view.assert_called_once()

    @pytest.mark.asyncio
    async def test_materialized_view_refresh_job_failure(self, scheduler):
        """Test materialized view refresh job failure"""
        scheduler.data_processor = AsyncMock()
        scheduler.data_processor.refresh_metrics_view.side_effect = Exception("View refresh error")
        
        # Should not raise exception
        await scheduler.materialized_view_refresh_job()
        
        scheduler.data_processor.refresh_metrics_view.assert_called_once()

    @pytest.mark.asyncio
    async def test_cleanup_job_success(self, scheduler):
        """Test successful cleanup job"""
        scheduler.data_processor = AsyncMock()
        
        await scheduler.cleanup_job()
        
        scheduler.data_processor.cleanup_old_data.assert_called_once_with(days_to_keep=90)

    @pytest.mark.asyncio
    async def test_cleanup_job_failure(self, scheduler):
        """Test cleanup job failure"""
        scheduler.data_processor = AsyncMock()
        scheduler.data_processor.cleanup_old_data.side_effect = Exception("Cleanup error")
        
        # Should not raise exception
        await scheduler.cleanup_job()
        
        scheduler.data_processor.cleanup_old_data.assert_called_once()

    @pytest.mark.asyncio
    async def test_trigger_manual_collection_success(self, scheduler):
        """Test successful manual collection trigger"""
        with patch.object(scheduler, 'daily_collection_job', new_callable=AsyncMock) as mock_job:
            result = await scheduler.trigger_manual_collection()
            
            assert result is True
            mock_job.assert_called_once()

    @pytest.mark.asyncio
    async def test_trigger_manual_collection_failure(self, scheduler):
        """Test manual collection trigger failure"""
        with patch.object(scheduler, 'daily_collection_job', new_callable=AsyncMock) as mock_job:
            mock_job.side_effect = Exception("Collection failed")
            
            result = await scheduler.trigger_manual_collection()
            
            assert result is False

    @pytest.mark.asyncio
    async def test_start_success(self, scheduler):
        """Test successful scheduler start"""
        with patch.object(scheduler, 'initialize', new_callable=AsyncMock) as mock_init, \
             patch('asyncio.create_task') as mock_create_task:
            
            scheduler.metrics_exporter = AsyncMock()
            
            await scheduler.start()
            
            mock_init.assert_called_once()
            assert scheduler.is_running is True
            assert scheduler.scheduler.running is True
            mock_create_task.assert_called_once()

    @pytest.mark.asyncio
    async def test_start_already_running(self, scheduler):
        """Test starting scheduler when already running"""
        scheduler.is_running = True
        
        with patch.object(scheduler, 'initialize', new_callable=AsyncMock) as mock_init:
            await scheduler.start()
            
            mock_init.assert_not_called()

    @pytest.mark.asyncio
    async def test_start_failure(self, scheduler):
        """Test scheduler start failure"""
        with patch.object(scheduler, 'initialize', new_callable=AsyncMock) as mock_init:
            mock_init.side_effect = Exception("Start failed")
            
            with pytest.raises(Exception, match="Start failed"):
                await scheduler.start()

    @pytest.mark.asyncio
    async def test_stop_success(self, scheduler):
        """Test successful scheduler stop"""
        scheduler.is_running = True
        scheduler.data_processor = AsyncMock()
        scheduler.scheduler.start()  # Start the scheduler first
        
        await scheduler.stop()
        
        assert scheduler.is_running is False
        assert scheduler.scheduler.running is False
        scheduler.data_processor.close.assert_called_once()

    @pytest.mark.asyncio
    async def test_stop_not_running(self, scheduler):
        """Test stopping scheduler when not running"""
        scheduler.is_running = False
        
        await scheduler.stop()
        
        # Should complete without error

    def test_get_job_status(self, scheduler):
        """Test job status retrieval"""
        scheduler.is_running = True
        scheduler.current_run_id = 'test-run-id'
        scheduler._schedule_jobs()
        
        status = scheduler.get_job_status()
        
        assert status['scheduler_running'] is True
        assert status['current_run_id'] == 'test-run-id'
        assert 'jobs' in status
        assert len(status['jobs']) > 0
        
        # Verify job structure
        for job in status['jobs']:
            assert 'id' in job
            assert 'name' in job
            assert 'trigger' in job

    @pytest.mark.asyncio
    async def test_daily_collection_job_success(self, scheduler, mock_data_processor, mock_metrics_exporter):
        """Test successful daily collection job execution"""
        scheduler.data_processor = mock_data_processor
        scheduler.metrics_exporter = mock_metrics_exporter
        
        # Mock event logs and API calls
        test_event_logs = [
            EventLogRaw(
                id='test-elf-1',
                event_type='RestApi',
                log_date=datetime.utcnow(),
                log_file='/test/path/1',
                file_size=1000,
                created_date=datetime.utcnow()
            )
        ]
        test_api_calls = create_sample_api_calls(count=5)
        
        # Mock processing result
        mock_processing_result = Mock()
        mock_processing_result.records_processed = 5
        mock_processing_result.records_failed = 0
        mock_data_processor.bulk_insert_api_calls.return_value = mock_processing_result
        
        with patch.object(scheduler, '_get_event_logs_from_salesforce') as mock_get_logs, \
             patch.object(scheduler, '_download_event_log_content') as mock_download, \
             patch.object(scheduler, '_parse_event_log_content') as mock_parse:
            
            mock_get_logs.return_value = test_event_logs
            mock_download.return_value = b'test content'
            mock_parse.return_value = test_api_calls
            
            await scheduler.daily_collection_job()
            
            # Verify processing flow
            mock_data_processor.start_processing_run.assert_called_once()
            mock_get_logs.assert_called_once()
            mock_download.assert_called_once()
            mock_parse.assert_called_once()
            mock_data_processor.bulk_insert_api_calls.assert_called_once()
            mock_data_processor.complete_processing_run.assert_called_once()

    @pytest.mark.asyncio
    async def test_daily_collection_job_no_logs(self, scheduler, mock_data_processor):
        """Test daily collection job with no event logs"""
        scheduler.data_processor = mock_data_processor
        
        with patch.object(scheduler, '_get_event_logs_from_salesforce') as mock_get_logs:
            mock_get_logs.return_value = []
            
            await scheduler.daily_collection_job()
            
            mock_data_processor.start_processing_run.assert_called_once()
            mock_data_processor.complete_processing_run.assert_called_once_with(
                'test-run-id', 'completed', 0, 0, 0
            )

    @pytest.mark.asyncio
    async def test_daily_collection_job_with_errors(self, scheduler, mock_data_processor, mock_metrics_exporter):
        """Test daily collection job with processing errors"""
        scheduler.data_processor = mock_data_processor
        scheduler.metrics_exporter = mock_metrics_exporter
        
        # Mock event logs
        test_event_logs = [
            EventLogRaw(
                id='test-elf-1',
                event_type='RestApi',
                log_date=datetime.utcnow(),
                log_file='/test/path/1',
                file_size=1000,
                created_date=datetime.utcnow()
            )
        ]
        
        with patch.object(scheduler, '_get_event_logs_from_salesforce') as mock_get_logs, \
             patch.object(scheduler, '_download_event_log_content') as mock_download, \
             patch.object(scheduler, '_parse_event_log_content') as mock_parse:
            
            mock_get_logs.return_value = test_event_logs
            mock_download.return_value = None  # Simulate download failure
            
            await scheduler.daily_collection_job()
            
            # Verify error handling
            mock_data_processor.update_event_log_status.assert_called_with(
                'test-elf-1', 'failed', 0, 1
            )
            mock_data_processor.complete_processing_run.assert_called_once()
            call_args = mock_data_processor.complete_processing_run.call_args[0]
            assert call_args[1] == 'completed_with_errors'  # status
            assert call_args[4] == 1  # errors count

    @pytest.mark.asyncio
    async def test_daily_collection_job_complete_failure(self, scheduler, mock_data_processor):
        """Test daily collection job complete failure"""
        scheduler.data_processor = mock_data_processor
        
        with patch.object(scheduler, '_get_event_logs_from_salesforce') as mock_get_logs:
            mock_get_logs.side_effect = Exception("Complete failure")
            
            await scheduler.daily_collection_job()
            
            # Verify failure handling
            mock_data_processor.complete_processing_run.assert_called()
            call_args = mock_data_processor.complete_processing_run.call_args[0]
            assert call_args[1] == 'failed'  # status
            assert call_args[4] == 1  # errors count
            assert 'Complete failure' in call_args[5]  # error message