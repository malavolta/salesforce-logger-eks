from datetime import datetime
from typing import Optional, Dict, Any
from pydantic import BaseModel, Field, validator
from decimal import Decimal
import decimal
import ipaddress


class ApiCall(BaseModel):
    """Normalized API call record from Salesforce Event Logs"""
    
    # Primary identifiers
    request_id: str = Field(..., description="Unique request identifier")
    event_log_id: str = Field(..., description="Source EventLogFile Id")
    event_type: str = Field(..., description="API or RestApi")
    
    # Timing information
    timestamp: datetime = Field(..., description="When the API call occurred")
    timestamp_derived: Optional[datetime] = Field(None, description="Derived timestamp in UTC")
    run_time: Optional[int] = Field(None, description="Total runtime in milliseconds")
    cpu_time: Optional[int] = Field(None, description="CPU time in milliseconds")
    db_total_time: Optional[int] = Field(None, description="Database time in microseconds")
    db_cpu_time: Optional[int] = Field(None, description="Database CPU time in microseconds")
    
    # Request details
    uri: Optional[str] = Field(None, description="API endpoint URI")
    method: Optional[str] = Field(None, description="HTTP method (GET, POST, etc.)")
    method_name: Optional[str] = Field(None, description="SOAP method name (for API type)")
    api_type: Optional[str] = Field(None, description="API type (S=SOAP, P=Partner)")
    api_version: Optional[str] = Field(None, description="API version")
    media_type: Optional[str] = Field(None, description="Content-Type header")
    
    # Response details
    status_code: Optional[int] = Field(None, description="HTTP status code")
    request_status: Optional[str] = Field(None, description="Request status (S=Success, F=Failure)")
    request_size: Optional[int] = Field(None, description="Request size in bytes")
    response_size: Optional[int] = Field(None, description="Response size in bytes")
    
    # User and organization
    organization_id: str = Field(..., description="Salesforce organization ID")
    user_id: str = Field(..., description="User ID who made the call")
    user_id_derived: Optional[str] = Field(None, description="Derived user ID with suffix")
    user_type: Optional[str] = Field(None, description="Type of user")
    session_key: Optional[str] = Field(None, description="Session key")
    login_key: Optional[str] = Field(None, description="Login key")
    
    # Data processing details
    entity_name: Optional[str] = Field(None, description="Salesforce object being accessed")
    rows_processed: Optional[Decimal] = Field(None, description="Number of rows processed")
    number_fields: Optional[Decimal] = Field(None, description="Number of fields processed")
    db_blocks: Optional[Decimal] = Field(None, description="Database blocks accessed")
    
    # Client information
    client_name: Optional[str] = Field(None, description="Client application name")
    client_ip: Optional[str] = Field(None, description="Client IP address")
    connected_app_id: Optional[str] = Field(None, description="Connected App ID")
    user_agent: Optional[str] = Field(None, description="User Agent string")
    
    # Error handling
    exception_message: Optional[str] = Field(None, description="Exception message if any")
    
    # Processing metadata
    processed_at: datetime = Field(default_factory=datetime.utcnow, description="When this record was processed")
    processing_run_id: Optional[str] = Field(None, description="Processing run that created this record")
    
    # Additional fields for queries/filters
    uri_id_derived: Optional[str] = Field(None, description="Derived URI identifier")
    query: Optional[str] = Field(None, description="SOQL query if applicable")
    
    class Config:
        from_attributes = True
        json_encoders = {
            datetime: lambda dt: dt.isoformat(),
            Decimal: lambda d: float(d) if d else None
        }

    @validator('timestamp', 'timestamp_derived', pre=True)
    def parse_datetime(cls, v):
        if isinstance(v, str):
            # Handle Salesforce timestamp format YYYYMMDDHHMMSS.sss
            if '.' in v and len(v) == 18 and v[:8].isdigit():
                # Format: 20250812123215.543
                date_part = v[:8]  # 20250812
                time_part = v[8:14]  # 123215
                microsec = v[15:18]  # 543
                
                year = int(date_part[:4])
                month = int(date_part[4:6])
                day = int(date_part[6:8])
                hour = int(time_part[:2])
                minute = int(time_part[2:4])
                second = int(time_part[4:6])
                microsecond = int(microsec) * 1000  # Convert to microseconds
                
                return datetime(year, month, day, hour, minute, second, microsecond)
            
            # Handle ISO format
            elif v.endswith('Z'):
                return datetime.fromisoformat(v.replace('Z', '+00:00'))
            elif 'T' in v:
                return datetime.fromisoformat(v)
        
        return v

    @validator('client_ip')
    def validate_ip(cls, v):
        if v:
            try:
                ipaddress.ip_address(v)
                return v
            except ValueError:
                # Return as-is if not a valid IP, might be proxy info
                return v
        return v

    @validator('status_code')
    def validate_status_code(cls, v):
        if v is not None:
            return int(v) if str(v).isdigit() else None
        return v

    @validator('rows_processed', 'number_fields', 'db_blocks', pre=True)
    def parse_decimal_fields(cls, v):
        if v is None or v == '':
            return None
        try:
            return Decimal(str(v))
        except (ValueError, TypeError, decimal.InvalidOperation) as e:
            # Log the parsing error for debugging but return None to continue processing
            import structlog
            logger = structlog.get_logger()
            logger.warning("Failed to parse decimal field", value=v, error=str(e))
            return None

    def get_endpoint_normalized(self) -> Optional[str]:
        """Get normalized endpoint for grouping/metrics"""
        if not self.uri:
            return None
        
        # Remove query parameters and normalize paths
        uri = self.uri.split('?')[0]
        
        # Common normalizations for Salesforce APIs
        normalizations = [
            # Replace IDs with placeholder
            (r'/v\d+\.\d+/sobjects/\w+/[a-zA-Z0-9]{15,18}', '/vX.X/sobjects/{object}/{id}'),
            (r'/v\d+\.\d+/query', '/vX.X/query'),
            (r'/v\d+\.\d+/sobjects/\w+/describe', '/vX.X/sobjects/{object}/describe'),
            (r'/v\d+\.\d+/sobjects/\w+', '/vX.X/sobjects/{object}'),
            (r'/v\d+\.\d+/', '/vX.X/'),
        ]
        
        import re
        for pattern, replacement in normalizations:
            uri = re.sub(pattern, replacement, uri)
        
        return uri

    def is_successful(self) -> bool:
        """Check if the API call was successful"""
        if self.status_code:
            return 200 <= self.status_code < 300
        if self.request_status:
            return self.request_status == 'S'
        return False

    def get_response_time_seconds(self) -> Optional[float]:
        """Get response time in seconds"""
        if self.run_time:
            return self.run_time / 1000.0
        return None


class ApiCallSummary(BaseModel):
    """Summary statistics for API calls"""
    endpoint: str
    method: Optional[str]
    total_calls: int
    successful_calls: int
    failed_calls: int
    avg_response_time_ms: Optional[float]
    p95_response_time_ms: Optional[float]
    p99_response_time_ms: Optional[float]
    total_bytes_transferred: int
    unique_users: int
    time_period_start: datetime
    time_period_end: datetime
    
    class Config:
        from_attributes = True
        json_encoders = {
            datetime: lambda dt: dt.isoformat()
        }

    def error_rate(self) -> float:
        """Calculate error rate as percentage"""
        if self.total_calls == 0:
            return 0.0
        return (self.failed_calls / self.total_calls) * 100