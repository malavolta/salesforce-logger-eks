from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, validator
import uuid


class EventLogRaw(BaseModel):
    """Raw Event Log File record from Salesforce"""
    id: str = Field(..., description="EventLogFile Id")
    event_type: str = Field(..., description="Type of event (API, RestApi, etc.)")
    log_date: datetime = Field(..., description="Date of the log")
    log_file: Optional[str] = Field(None, description="LogFile URL path")
    file_size: Optional[int] = Field(None, description="Size of the log file in bytes")
    created_date: datetime = Field(..., description="When the log file was created")
    records_count: Optional[int] = Field(None, description="Number of records in the file")
    processed: bool = Field(default=False, description="Whether this log has been processed")
    processing_timestamp: Optional[datetime] = Field(None, description="When this log was processed")
    processing_run_id: Optional[str] = Field(None, description="ID of the processing run")
    
    class Config:
        from_attributes = True
        json_encoders = {
            datetime: lambda dt: dt.isoformat()
        }

    @validator('log_date', 'created_date', pre=True)
    def parse_datetime(cls, v):
        if isinstance(v, str):
            # Handle Salesforce datetime format
            if v.endswith('Z'):
                return datetime.fromisoformat(v.replace('Z', '+00:00'))
            elif 'T' in v:
                return datetime.fromisoformat(v)
        return v


class EventLogProcessingRun(BaseModel):
    """Tracks processing runs for Event Log Files"""
    run_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    started_at: datetime = Field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = None
    status: str = Field(default="running", description="running, completed, failed")
    logs_processed: int = Field(default=0)
    records_processed: int = Field(default=0)
    errors_count: int = Field(default=0)
    error_details: Optional[str] = None
    metadata: dict = Field(default_factory=dict)
    
    class Config:
        from_attributes = True
        json_encoders = {
            datetime: lambda dt: dt.isoformat()
        }


class EventLogFileDownload(BaseModel):
    """Represents a downloaded and processed Event Log File"""
    event_log_id: str = Field(..., description="EventLogFile Id")
    event_type: str = Field(..., description="Type of event")
    file_path: Optional[str] = Field(None, description="Local file path if saved")
    content_size: int = Field(default=0, description="Size of downloaded content")
    records_parsed: int = Field(default=0, description="Number of records successfully parsed")
    parsing_errors: int = Field(default=0, description="Number of parsing errors")
    download_timestamp: datetime = Field(default_factory=datetime.utcnow)
    processing_status: str = Field(default="pending", description="pending, processing, completed, failed")
    
    class Config:
        from_attributes = True
        json_encoders = {
            datetime: lambda dt: dt.isoformat()
        }