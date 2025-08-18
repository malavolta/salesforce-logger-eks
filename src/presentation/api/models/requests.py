"""API request models."""

from typing import List, Optional
from datetime import datetime
from pydantic import BaseModel, Field, validator


class CollectEventLogsRequest(BaseModel):
    """Request model for collecting event logs."""
    
    start_date: Optional[datetime] = Field(None, description="Start date for collection")
    end_date: Optional[datetime] = Field(None, description="End date for collection")
    event_types: Optional[List[str]] = Field(None, description="Event types to collect")
    strategy: str = Field("NEW_ONLY", description="Collection strategy")
    batch_size: int = Field(100, ge=1, le=1000, description="Batch size")
    max_concurrent: int = Field(5, ge=1, le=20, description="Max concurrent operations")
    force_reprocess: bool = Field(False, description="Force reprocessing")
    
    @validator('strategy')
    def validate_strategy(cls, v):
        valid_strategies = ["ALL", "NEW_ONLY", "RETRY_FAILED", "SPECIFIC_TYPES"]
        if v not in valid_strategies:
            raise ValueError(f"Strategy must be one of {valid_strategies}")
        return v


class GetEventLogsParams(BaseModel):
    """Query parameters for getting event logs."""
    
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    event_types: Optional[List[str]] = None
    processing_status: Optional[str] = None
    organization_id: Optional[str] = None
    page: int = Field(1, ge=1)
    page_size: int = Field(50, ge=1, le=200)
    sort_by: Optional[str] = "LOG_DATE"
    sort_order: Optional[str] = "DESC"
    include_summary: bool = False