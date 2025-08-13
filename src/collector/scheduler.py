import asyncio
import os
import requests
import gzip
import base64
import io
import structlog
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from simple_salesforce import Salesforce
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
import pandas as pd

from src.config.settings import settings
from src.models.api_call import ApiCall
from src.models.event_log import EventLogRaw, EventLogProcessingRun
from src.collector.event_log_parser import EventLogParser, BatchEventLogParser
from src.services.data_processor import DataProcessor
from src.services.metrics_exporter import ApiMetricsExporter

logger = structlog.get_logger()


class EventLogScheduler:
    """
    Main scheduler for Salesforce Event Log collection and processing
    Handles daily downloads, parsing, and storage of Event Logs
    """
    
    def __init__(self):
        self.scheduler = AsyncIOScheduler()
        self.sf_client = None
        self.data_processor = None
        self.metrics_exporter = None
        self.is_running = False
        self.current_run_id = None
        
        # Configure scheduler timezone and job persistence
        self.scheduler.configure(
            job_defaults={
                'coalesce': True,
                'max_instances': 1,
                'misfire_grace_time': 3600  # 1 hour grace period
            }
        )

    async def initialize(self):
        """Initialize all components"""
        logger.info("Initializing Event Log Scheduler")
        
        try:
            # Initialize Salesforce client
            await self._init_salesforce_client()
            
            # Initialize data processor
            self.data_processor = DataProcessor()
            await self.data_processor.create_pool()
            await self.data_processor.ensure_database_schema()
            
            # Initialize metrics exporter
            self.metrics_exporter = ApiMetricsExporter(self.data_processor.pool)
            
            # Schedule jobs
            self._schedule_jobs()
            
            logger.info("Event Log Scheduler initialized successfully")
            
        except Exception as e:
            logger.error("Failed to initialize Event Log Scheduler", error=str(e))
            raise

    async def _init_salesforce_client(self):
        """Initialize Salesforce connection"""
        if settings.test_mode:
            logger.info("Running in test mode - Salesforce client will use mock data")
            return
            
        try:
            self.sf_client = Salesforce(
                username=settings.sf_username,
                password=settings.sf_password,
                security_token=settings.sf_token,
                domain=settings.sf_domain
            )
            logger.info("Connected to Salesforce", instance=self.sf_client.sf_instance)
            
        except Exception as e:
            logger.error("Failed to connect to Salesforce", error=str(e))
            if not settings.test_mode:
                raise

    def _schedule_jobs(self):
        """Schedule all recurring jobs"""
        
        # Main daily collection job at 2 AM
        self.scheduler.add_job(
            self.daily_collection_job,
            CronTrigger(hour=2, minute=0),  # 2:00 AM daily
            id='daily_event_log_collection',
            name='Daily Event Log Collection',
            replace_existing=True
        )
        
        # Metrics refresh job every 5 minutes
        self.scheduler.add_job(
            self.metrics_refresh_job,
            CronTrigger(minute='*/5'),  # Every 5 minutes
            id='metrics_refresh',
            name='Metrics Refresh',
            replace_existing=True
        )
        
        # Materialized view refresh every hour
        self.scheduler.add_job(
            self.materialized_view_refresh_job,
            CronTrigger(minute=0),  # Top of every hour
            id='materialized_view_refresh',
            name='Materialized View Refresh',
            replace_existing=True
        )
        
        # Weekly cleanup job on Sundays at 3 AM
        self.scheduler.add_job(
            self.cleanup_job,
            CronTrigger(day_of_week=6, hour=3, minute=0),  # Sunday at 3 AM
            id='weekly_cleanup',
            name='Weekly Data Cleanup',
            replace_existing=True
        )
        
        logger.info("All jobs scheduled successfully")

    async def daily_collection_job(self):
        """Main job that runs daily to collect and process Event Logs"""
        logger.info("Starting daily Event Log collection job")
        
        try:
            # Start processing run
            run_id = await self.data_processor.start_processing_run({
                'job_type': 'daily_collection',
                'target_date': (datetime.utcnow() - timedelta(days=1)).date().isoformat(),
                'scheduler': True
            })
            
            self.current_run_id = run_id
            
            # Get Event Log Files from yesterday
            event_logs = await self._get_event_logs_from_salesforce()
            
            if not event_logs:
                logger.info("No Event Log Files found for processing")
                await self.data_processor.complete_processing_run(
                    run_id, 'completed', 0, 0, 0
                )
                return
            
            # Process each Event Log File
            total_api_calls = 0
            total_files_processed = 0
            total_errors = 0
            
            for event_log in event_logs:
                try:
                    # Store event log record
                    await self.data_processor.store_event_log_record(event_log, run_id)
                    
                    # Download and parse content
                    content = await self._download_event_log_content(event_log)
                    if content:
                        api_calls = await self._parse_event_log_content(
                            content, event_log.id, event_log.event_type
                        )
                        
                        if api_calls:
                            # Store API calls in database
                            result = await self.data_processor.bulk_insert_api_calls(
                                api_calls, run_id
                            )
                            
                            # Update metrics in real-time
                            for api_call in api_calls:
                                await self.metrics_exporter.record_api_call_real_time(api_call)
                            
                            total_api_calls += result.records_processed
                            total_files_processed += 1
                            
                            # Update event log status
                            await self.data_processor.update_event_log_status(
                                event_log.id, 'completed', len(api_calls), result.records_failed
                            )
                            
                            logger.info(
                                "Processed Event Log File",
                                event_log_id=event_log.id,
                                event_type=event_log.event_type,
                                api_calls=result.records_processed,
                                failed=result.records_failed
                            )
                        else:
                            await self.data_processor.update_event_log_status(
                                event_log.id, 'failed', 0, 1
                            )
                            total_errors += 1
                    else:
                        await self.data_processor.update_event_log_status(
                            event_log.id, 'failed', 0, 1
                        )
                        total_errors += 1
                        
                except Exception as e:
                    total_errors += 1
                    logger.error(
                        "Failed to process Event Log File",
                        event_log_id=event_log.id,
                        error=str(e)
                    )
                    
                    await self.data_processor.update_event_log_status(
                        event_log.id, 'failed', 0, 1
                    )
            
            # Complete processing run
            await self.data_processor.complete_processing_run(
                run_id, 
                'completed' if total_errors == 0 else 'completed_with_errors',
                total_files_processed,
                total_api_calls,
                total_errors
            )
            
            logger.info(
                "Daily collection job completed",
                run_id=run_id,
                files_processed=total_files_processed,
                api_calls_processed=total_api_calls,
                errors=total_errors
            )
            
        except Exception as e:
            logger.error("Daily collection job failed", error=str(e))
            
            if self.current_run_id:
                await self.data_processor.complete_processing_run(
                    self.current_run_id, 'failed', 0, 0, 1, str(e)
                )
        
        finally:
            self.current_run_id = None

    async def _get_event_logs_from_salesforce(self) -> List[EventLogRaw]:
        """Query Salesforce for Event Log Files from yesterday"""
        if settings.test_mode:
            logger.info("Generating test Event Log Files")
            return self._generate_test_event_logs()
        
        try:
            # Query for yesterday's Event Log Files
            yesterday = datetime.utcnow() - timedelta(days=1)
            start_date = yesterday.strftime('%Y-%m-%dT00:00:00.000Z')
            end_date = yesterday.strftime('%Y-%m-%dT23:59:59.999Z')
            
            query = f"""
                SELECT Id, EventType, LogDate, LogFile, 
                       LogFileLength, CreatedDate
                FROM EventLogFile
                WHERE LogDate >= {start_date}
                AND LogDate <= {end_date}
                AND EventType IN ('RestApi', 'API')
                ORDER BY LogDate DESC
            """
            
            result = self.sf_client.query(query)
            logs = result.get('records', [])
            
            # Convert to EventLogRaw objects
            event_logs = []
            for log in logs:
                event_log = EventLogRaw(
                    id=log['Id'],
                    event_type=log['EventType'],
                    log_date=datetime.fromisoformat(log['LogDate'].replace('Z', '+00:00')),
                    log_file=log.get('LogFile'),
                    file_size=log.get('LogFileLength', 0),
                    created_date=datetime.fromisoformat(log['CreatedDate'].replace('Z', '+00:00'))
                )
                event_logs.append(event_log)
            
            logger.info(
                "Retrieved Event Log Files from Salesforce",
                count=len(event_logs),
                date=yesterday.date().isoformat()
            )
            
            return event_logs
            
        except Exception as e:
            logger.error("Failed to retrieve Event Log Files from Salesforce", error=str(e))
            return []

    def _generate_test_event_logs(self) -> List[EventLogRaw]:
        """Generate test Event Log Files for development"""
        yesterday = datetime.utcnow() - timedelta(days=1)
        
        test_logs = []
        for event_type in ['RestApi', 'API']:
            for i in range(2):  # Generate 2 files per type
                event_log = EventLogRaw(
                    id=f'0AT000000{event_type}{i:06d}',
                    event_type=event_type,
                    log_date=yesterday,
                    log_file=f'/services/data/v60.0/sobjects/EventLogFile/0AT000000{event_type}{i:06d}/LogFile',
                    file_size=50000 + i * 10000,
                    created_date=yesterday + timedelta(hours=1),
                    records_count=100 + i * 50
                )
                test_logs.append(event_log)
        
        return test_logs

    async def _download_event_log_content(self, event_log: EventLogRaw) -> Optional[bytes]:
        """Download Event Log File content using servlet or REST API"""
        if settings.test_mode:
            # Return mock CSV content for testing
            return self._generate_test_csv_content(event_log.event_type)
        
        try:
            # Try servlet method first
            content = await self._download_via_servlet(event_log.id)
            
            # Fallback to REST API if servlet fails
            if not content and event_log.log_file:
                content = await self._download_via_rest_api(event_log.log_file)
            
            return content
            
        except Exception as e:
            logger.error(
                "Failed to download Event Log File content",
                event_log_id=event_log.id,
                error=str(e)
            )
            return None

    async def _download_via_servlet(self, elf_id: str) -> Optional[bytes]:
        """Download using FileDownload servlet"""
        try:
            servlet_url = f"https://{self.sf_client.sf_instance}/servlet/servlet.FileDownload?file={elf_id}"
            
            headers = {
                'Authorization': f'Bearer {self.sf_client.session_id}',
                'Cookie': f'sid={self.sf_client.session_id}',
                'Accept': 'text/csv, application/octet-stream, */*'
            }
            
            response = requests.get(servlet_url, headers=headers, allow_redirects=True)
            
            if response.status_code == 200:
                return response.content
            else:
                logger.warning(
                    "Servlet download failed",
                    elf_id=elf_id,
                    status_code=response.status_code
                )
                return None
                
        except Exception as e:
            logger.error("Servlet download error", elf_id=elf_id, error=str(e))
            return None

    async def _download_via_rest_api(self, log_file_path: str) -> Optional[bytes]:
        """Download using REST API"""
        try:
            full_url = f"https://{self.sf_client.sf_instance}{log_file_path}"
            headers = {
                'Authorization': f'Bearer {self.sf_client.session_id}',
                'Accept': 'application/octet-stream, text/csv, */*'
            }
            
            response = requests.get(full_url, headers=headers)
            
            if response.status_code == 200:
                return response.content
            else:
                logger.warning(
                    "REST API download failed",
                    path=log_file_path,
                    status_code=response.status_code
                )
                return None
                
        except Exception as e:
            logger.error("REST API download error", path=log_file_path, error=str(e))
            return None

    def _generate_test_csv_content(self, event_type: str) -> bytes:
        """Generate test CSV content for testing"""
        if event_type == 'RestApi':
            csv_content = """EVENT_TYPE,TIMESTAMP,REQUEST_ID,ORGANIZATION_ID,USER_ID,RUN_TIME,CPU_TIME,URI,SESSION_KEY,LOGIN_KEY,USER_TYPE,REQUEST_STATUS,DB_TOTAL_TIME,METHOD,MEDIA_TYPE,STATUS_CODE,USER_AGENT,ROWS_PROCESSED,NUMBER_FIELDS,DB_BLOCKS,DB_CPU_TIME,REQUEST_SIZE,RESPONSE_SIZE,ENTITY_NAME,CONNECTED_APP_ID,CLIENT_NAME,EXCEPTION_MESSAGE,QUERY,TIMESTAMP_DERIVED,USER_ID_DERIVED,CLIENT_IP,URI_ID_DERIVED
RestApi,20250812123215.543,54g3xYl1FXCgCBl7DXpdgF,00D1U0000012Rk1,0051U0000042tPb,129,36,/services/data/v51.0/query,UPpXUoeAbGwx8orQ,wKUT70mRo+eyhtoL,Standard,S,75600947,GET,application/json;charset=UTF-8,200,5400,1.0,1.0,14.0,0.0,0,178,ScratchOrgInfo,8881U0000023RdM,"""""",,,2025-08-12T12:32:15.544Z,0051U0000042tPbQAI,89.44.20.122,
RestApi,20250812123215.67,54g3xZdXjflNXBGPgO_Kkk,00D1U0000012Rk1,0051U0000042tPb,21,14,/services/data/v51.0/sobjects/Account,UPpXUoeAbGwx8orQ,wKUT70mRo+eyhtoL,Standard,S,4252885,POST,application/json;charset=UTF-8,201,5400,1.0,1.0,11.0,0.0,156,298,Account,8881U0000023RdM,"""""",,,2025-08-12T12:32:15.673Z,0051U0000042tPbQAI,89.44.20.122,"""
        else:  # API
            csv_content = """EVENT_TYPE,TIMESTAMP,REQUEST_ID,ORGANIZATION_ID,USER_ID,RUN_TIME,CPU_TIME,URI,SESSION_KEY,LOGIN_KEY,USER_TYPE,REQUEST_STATUS,DB_TOTAL_TIME,API_TYPE,API_VERSION,CLIENT_NAME,METHOD_NAME,ENTITY_NAME,ROWS_PROCESSED,REQUEST_SIZE,RESPONSE_SIZE,DB_BLOCKS,DB_CPU_TIME,EXCEPTION_MESSAGE,QUERY,TIMESTAMP_DERIVED,USER_ID_DERIVED,CLIENT_IP,URI_ID_DERIVED
API,20250812214348.023,54gY2nGFwbDpdBGPgOXRyk,00D1U0000012Rk1,0051U0000042tPb,20,10,Api,nLGI1lqDIPOmcH5g,,Standard,,10148214,P,63.0,,get_user_info,,,557,1516,214,0,,,2025-08-12T21:43:48.025Z,0051U0000042tPbQAI,89.44.20.122,
API,20250812214539.754,54gY9FdO_MAF_Bl7DWOkfk,00D1U0000012Rk1,0051U0000042tPb,780,257,Api,NiD9GVcQsbZAKj6C,3zJx0yvEOCZCgGxy,Standard,,343251951,S,64.0,,execute_anonymous_apex,,0.0,11707,156665,4859,70,,,2025-08-12T21:45:39.750Z,0051U0000042tPbQAI,89.44.20.122,"""
        
        return csv_content.encode('utf-8')

    async def _parse_event_log_content(self, content: bytes, event_log_id: str, 
                                     event_type: str) -> List[ApiCall]:
        """Parse Event Log File content to ApiCall objects"""
        try:
            parser = EventLogParser()
            api_calls = parser.parse_csv_content(content, event_log_id, event_type)
            
            logger.info(
                "Parsed Event Log File",
                event_log_id=event_log_id,
                event_type=event_type,
                api_calls=len(api_calls)
            )
            
            return api_calls
            
        except Exception as e:
            logger.error(
                "Failed to parse Event Log File content",
                event_log_id=event_log_id,
                event_type=event_type,
                error=str(e)
            )
            return []

    async def metrics_refresh_job(self):
        """Job to refresh Prometheus metrics"""
        try:
            await self.metrics_exporter.update_metrics_from_database()
            logger.debug("Metrics refreshed successfully")
        except Exception as e:
            logger.error("Failed to refresh metrics", error=str(e))

    async def materialized_view_refresh_job(self):
        """Job to refresh materialized views"""
        try:
            await self.data_processor.refresh_metrics_view()
            logger.debug("Materialized view refreshed successfully")
        except Exception as e:
            logger.error("Failed to refresh materialized view", error=str(e))

    async def cleanup_job(self):
        """Weekly cleanup job"""
        try:
            await self.data_processor.cleanup_old_data(days_to_keep=90)
            logger.info("Weekly cleanup completed")
        except Exception as e:
            logger.error("Failed to run cleanup job", error=str(e))

    async def trigger_manual_collection(self, target_date: Optional[str] = None):
        """Trigger manual collection for testing"""
        logger.info("Triggering manual collection", target_date=target_date)
        
        try:
            await self.daily_collection_job()
            return True
        except Exception as e:
            logger.error("Manual collection failed", error=str(e))
            return False

    async def start(self):
        """Start the scheduler"""
        if self.is_running:
            logger.warning("Scheduler is already running")
            return
        
        try:
            await self.initialize()
            self.scheduler.start()
            self.is_running = True
            
            # Start metrics periodic update
            asyncio.create_task(self.metrics_exporter.start_periodic_update())
            
            logger.info("Event Log Scheduler started successfully")
            
        except Exception as e:
            logger.error("Failed to start scheduler", error=str(e))
            raise

    async def stop(self):
        """Stop the scheduler"""
        if not self.is_running:
            return
        
        logger.info("Stopping Event Log Scheduler")
        
        self.scheduler.shutdown(wait=True)
        
        if self.data_processor:
            await self.data_processor.close()
        
        self.is_running = False
        logger.info("Event Log Scheduler stopped")

    def get_job_status(self) -> Dict[str, Any]:
        """Get status of all scheduled jobs"""
        jobs = []
        for job in self.scheduler.get_jobs():
            # Handle different APScheduler versions
            next_run = None
            if hasattr(job, 'next_run_time'):
                next_run = job.next_run_time.isoformat() if job.next_run_time else None
            elif hasattr(job, 'next_run'):
                next_run = job.next_run.isoformat() if job.next_run else None
            
            jobs.append({
                'id': job.id,
                'name': job.name if hasattr(job, 'name') else str(job.id),
                'next_run': next_run,
                'trigger': str(job.trigger) if hasattr(job, 'trigger') else 'unknown'
            })
        
        return {
            'scheduler_running': self.is_running,
            'current_run_id': self.current_run_id,
            'jobs': jobs
        }