"""Unit tests for EventLog entity."""

import pytest
from datetime import datetime, timedelta
from unittest.mock import Mock, patch

from src.domain.entities.event_log import EventLog
from src.domain.value_objects.event_type import EventType
from src.domain.value_objects.processing_status import ProcessingStatus
from src.domain.exceptions.domain_exceptions import (
    InvalidStateTransitionError,
    ProcessingNotAllowedError,
    DomainException
)


class TestEventLog:
    """Test suite for EventLog entity."""
    
    def test_create_valid_event_log(self):
        """Test creating a valid event log."""
        event_log = EventLog(
            id="test-001",
            event_type=EventType.API,
            log_date=datetime.now(),
            file_size=1024 * 1024,  # 1MB
            organization_id="00D000000000001"
        )
        
        assert event_log.id == "test-001"
        assert event_log.event_type == EventType.API
        assert event_log.file_size == 1024 * 1024
        assert event_log.processing_status == ProcessingStatus.PENDING
        assert event_log.processing_attempts == 0
        assert event_log.can_be_processed() is True
    
    def test_invalid_file_size_raises_exception(self):
        """Test that negative file size raises exception."""
        with pytest.raises(ValueError, match="File size must be non-negative"):
            EventLog(
                id="test-001",
                event_type=EventType.API,
                log_date=datetime.now(),
                file_size=-100,
                organization_id="00D000000000001"
            )
    
    def test_start_processing_from_pending(self):
        """Test starting processing from pending state."""
        event_log = EventLog(
            id="test-001",
            event_type=EventType.API,
            log_date=datetime.now(),
            file_size=1024,
            organization_id="00D000000000001"
        )
        
        # Start processing
        event_log.start_processing()
        
        assert event_log.processing_status == ProcessingStatus.PROCESSING
        assert event_log.processing_started_at is not None
        assert event_log.can_be_processed() is False
    
    def test_start_processing_from_invalid_state_raises_exception(self):
        """Test that starting processing from completed state raises exception."""
        event_log = EventLog(
            id="test-001",
            event_type=EventType.API,
            log_date=datetime.now(),
            file_size=1024,
            organization_id="00D000000000001",
            processing_status=ProcessingStatus.COMPLETED
        )
        
        with pytest.raises(ProcessingNotAllowedError):
            event_log.start_processing()
    
    def test_complete_processing(self):
        """Test completing processing successfully."""
        event_log = EventLog(
            id="test-001",
            event_type=EventType.API,
            log_date=datetime.now(),
            file_size=1024,
            organization_id="00D000000000001"
        )
        
        # Start and complete processing
        event_log.start_processing()
        event_log.complete_processing(records_processed=100, processing_duration_ms=5000)
        
        assert event_log.processing_status == ProcessingStatus.COMPLETED
        assert event_log.records_processed == 100
        assert event_log.processing_duration_ms == 5000
        assert event_log.processing_completed_at is not None
        assert event_log.can_be_processed() is False
    
    def test_fail_processing(self):
        """Test failing processing with error."""
        event_log = EventLog(
            id="test-001",
            event_type=EventType.API,
            log_date=datetime.now(),
            file_size=1024,
            organization_id="00D000000000001"
        )
        
        # Start and fail processing
        event_log.start_processing()
        event_log.fail_processing("Connection timeout")
        
        assert event_log.processing_status == ProcessingStatus.FAILED
        assert event_log.error_message == "Connection timeout"
        assert event_log.processing_completed_at is not None
        assert event_log.can_be_reprocessed() is True
    
    def test_retry_processing(self):
        """Test retry logic."""
        event_log = EventLog(
            id="test-001",
            event_type=EventType.API,
            log_date=datetime.now(),
            file_size=1024,
            organization_id="00D000000000001"
        )
        
        # First attempt
        event_log.start_processing()
        event_log.fail_processing("Error 1")
        assert event_log.retry_count == 0
        
        # Retry
        event_log.retry_processing()
        assert event_log.retry_count == 1
        assert event_log.processing_status == ProcessingStatus.PENDING
        assert event_log.can_be_processed() is True
    
    def test_max_retry_limit(self):
        """Test that retry limit is enforced."""
        event_log = EventLog(
            id="test-001",
            event_type=EventType.API,
            log_date=datetime.now(),
            file_size=1024,
            organization_id="00D000000000001",
            retry_count=2  # Already at max
        )
        
        event_log.processing_status = ProcessingStatus.FAILED
        
        with pytest.raises(ProcessingNotAllowedError, match="Maximum retry attempts"):
            event_log.retry_processing()
    
    def test_can_be_processed_logic(self):
        """Test can_be_processed business logic."""
        # Pending - can process
        event_log = EventLog(
            id="test-001",
            event_type=EventType.API,
            log_date=datetime.now(),
            file_size=1024,
            organization_id="00D000000000001"
        )
        assert event_log.can_be_processed() is True
        
        # Processing - cannot process
        event_log.processing_status = ProcessingStatus.PROCESSING
        assert event_log.can_be_processed() is False
        
        # Completed - cannot process
        event_log.processing_status = ProcessingStatus.COMPLETED
        assert event_log.can_be_processed() is False
        
        # Failed with retries - cannot process directly
        event_log.processing_status = ProcessingStatus.FAILED
        assert event_log.can_be_processed() is False
    
    def test_can_be_reprocessed_logic(self):
        """Test can_be_reprocessed business logic."""
        event_log = EventLog(
            id="test-001",
            event_type=EventType.API,
            log_date=datetime.now(),
            file_size=1024,
            organization_id="00D000000000001"
        )
        
        # Pending - can reprocess
        assert event_log.can_be_reprocessed() is True
        
        # Failed with retries available - can reprocess
        event_log.processing_status = ProcessingStatus.FAILED
        event_log.retry_count = 1
        assert event_log.can_be_reprocessed() is True
        
        # Failed with max retries - cannot reprocess
        event_log.retry_count = 3
        assert event_log.can_be_reprocessed() is False
        
        # Completed - cannot reprocess
        event_log.processing_status = ProcessingStatus.COMPLETED
        assert event_log.can_be_reprocessed() is False
    
    def test_is_expired(self):
        """Test expiration logic based on retention policy."""
        # Recent log - not expired
        event_log = EventLog(
            id="test-001",
            event_type=EventType.API,
            log_date=datetime.now() - timedelta(days=10),
            file_size=1024,
            organization_id="00D000000000001"
        )
        assert event_log.is_expired() is False
        
        # Old log - expired
        event_log_old = EventLog(
            id="test-002",
            event_type=EventType.API,
            log_date=datetime.now() - timedelta(days=100),
            file_size=1024,
            organization_id="00D000000000001"
        )
        # API logs have 90 day retention
        assert event_log_old.is_expired() is True
    
    def test_is_large_file(self):
        """Test large file detection."""
        # Small file
        small_log = EventLog(
            id="test-001",
            event_type=EventType.API,
            log_date=datetime.now(),
            file_size=1024 * 1024,  # 1MB
            organization_id="00D000000000001"
        )
        assert small_log.is_large_file() is False
        
        # Large file
        large_log = EventLog(
            id="test-002",
            event_type=EventType.API,
            log_date=datetime.now(),
            file_size=200 * 1024 * 1024,  # 200MB
            organization_id="00D000000000001"
        )
        assert large_log.is_large_file() is True
    
    def test_get_priority(self):
        """Test priority calculation."""
        # Failed log has high priority
        failed_log = EventLog(
            id="test-001",
            event_type=EventType.API,
            log_date=datetime.now(),
            file_size=1024,
            organization_id="00D000000000001",
            processing_status=ProcessingStatus.FAILED
        )
        
        # Security log has high priority
        security_log = EventLog(
            id="test-002",
            event_type=EventType.LOGIN,
            log_date=datetime.now(),
            file_size=1024,
            organization_id="00D000000000001"
        )
        
        # Regular log has normal priority
        regular_log = EventLog(
            id="test-003",
            event_type=EventType.REPORT,
            log_date=datetime.now(),
            file_size=1024,
            organization_id="00D000000000001"
        )
        
        assert failed_log.get_priority() < regular_log.get_priority()
        assert security_log.get_priority() < regular_log.get_priority()
    
    def test_validate_invariants(self):
        """Test that invariants are validated."""
        event_log = EventLog(
            id="test-001",
            event_type=EventType.API,
            log_date=datetime.now(),
            file_size=1024,
            organization_id="00D000000000001"
        )
        
        # Start processing
        event_log.start_processing()
        
        # Manually corrupt state (this should not happen in normal flow)
        event_log.processing_status = ProcessingStatus.COMPLETED
        event_log.processing_completed_at = None  # Invalid state
        
        # Validate should detect the issue
        with pytest.raises(DomainException):
            event_log._validate_invariants()
    
    def test_update_metadata(self):
        """Test metadata update."""
        event_log = EventLog(
            id="test-001",
            event_type=EventType.API,
            log_date=datetime.now(),
            file_size=1024,
            organization_id="00D000000000001"
        )
        
        # Update metadata
        event_log.update_metadata({
            "source": "production",
            "region": "us-west-2"
        })
        
        assert event_log.metadata["source"] == "production"
        assert event_log.metadata["region"] == "us-west-2"
        assert event_log.updated_at is not None


class TestEventLogEdgeCases:
    """Test edge cases and error conditions."""
    
    def test_concurrent_processing_attempts(self):
        """Test that concurrent processing is prevented."""
        event_log = EventLog(
            id="test-001",
            event_type=EventType.API,
            log_date=datetime.now(),
            file_size=1024,
            organization_id="00D000000000001"
        )
        
        # First processing starts successfully
        event_log.start_processing()
        
        # Second attempt should fail
        with pytest.raises(ProcessingNotAllowedError):
            event_log.start_processing()
    
    def test_complete_without_starting(self):
        """Test that completing without starting raises error."""
        event_log = EventLog(
            id="test-001",
            event_type=EventType.API,
            log_date=datetime.now(),
            file_size=1024,
            organization_id="00D000000000001"
        )
        
        with pytest.raises(InvalidStateTransitionError):
            event_log.complete_processing(100, 5000)
    
    def test_negative_records_processed(self):
        """Test that negative records processed raises error."""
        event_log = EventLog(
            id="test-001",
            event_type=EventType.API,
            log_date=datetime.now(),
            file_size=1024,
            organization_id="00D000000000001"
        )
        
        event_log.start_processing()
        
        with pytest.raises(ValueError):
            event_log.complete_processing(records_processed=-10, processing_duration_ms=5000)
    
    def test_version_increment(self):
        """Test that version is incremented on updates."""
        event_log = EventLog(
            id="test-001",
            event_type=EventType.API,
            log_date=datetime.now(),
            file_size=1024,
            organization_id="00D000000000001"
        )
        
        initial_version = event_log.version
        
        # Start processing increments version
        event_log.start_processing()
        assert event_log.version == initial_version + 1
        
        # Complete processing increments version
        event_log.complete_processing(100, 5000)
        assert event_log.version == initial_version + 2