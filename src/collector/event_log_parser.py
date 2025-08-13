import csv
import io
import gzip
import base64
import pandas as pd
import structlog
from typing import List, Dict, Any, Optional, Union
from datetime import datetime
from src.models.api_call import ApiCall
from src.models.event_log import EventLogFileDownload

logger = structlog.get_logger()


class EventLogParser:
    """Parser for Salesforce Event Log Files, specifically API and RestApi types"""
    
    def __init__(self):
        self.supported_event_types = ['API', 'RestApi']
        self.parsing_stats = {
            'total_records': 0,
            'successful_records': 0,
            'failed_records': 0,
            'parsing_errors': []
        }

    def parse_csv_content(self, content: Union[str, bytes], event_log_id: str, event_type: str) -> List[ApiCall]:
        """
        Parse CSV content from Event Log File and convert to ApiCall objects
        
        Args:
            content: Raw content (string or bytes)
            event_log_id: EventLogFile ID
            event_type: Type of event (API or RestApi)
            
        Returns:
            List of ApiCall objects
        """
        logger.info(
            "Starting to parse Event Log File",
            event_log_id=event_log_id,
            event_type=event_type
        )
        
        # Reset parsing stats
        self._reset_stats()
        
        try:
            # Process content (decompress, decode if needed)
            csv_content = self._process_content(content)
            
            if not csv_content:
                logger.error("Failed to process content", event_log_id=event_log_id)
                return []
            
            # Parse CSV
            df = self._parse_csv_to_dataframe(csv_content)
            
            if df is None or df.empty:
                logger.warning("No data found in CSV", event_log_id=event_log_id)
                return []
            
            # Convert to ApiCall objects
            api_calls = []
            
            for index, row in df.iterrows():
                try:
                    api_call = self._row_to_api_call(row, event_log_id, event_type)
                    if api_call:
                        api_calls.append(api_call)
                        self.parsing_stats['successful_records'] += 1
                    else:
                        self.parsing_stats['failed_records'] += 1
                except Exception as e:
                    self.parsing_stats['failed_records'] += 1
                    self.parsing_stats['parsing_errors'].append({
                        'row_index': index,
                        'error': str(e)
                    })
                    logger.warning(
                        "Failed to parse row",
                        event_log_id=event_log_id,
                        row_index=index,
                        error=str(e)
                    )
            
            self.parsing_stats['total_records'] = len(df)
            
            logger.info(
                "Parsing completed",
                event_log_id=event_log_id,
                total_records=self.parsing_stats['total_records'],
                successful_records=self.parsing_stats['successful_records'],
                failed_records=self.parsing_stats['failed_records']
            )
            
            return api_calls
            
        except Exception as e:
            logger.error(
                "Failed to parse Event Log File",
                event_log_id=event_log_id,
                error=str(e)
            )
            raise

    def _process_content(self, content: Union[str, bytes]) -> Optional[str]:
        """
        Process raw content - decompress and decode if needed
        """
        if not content:
            return None
        
        # Convert to bytes if string
        if isinstance(content, str):
            content = content.encode('utf-8')
        
        try:
            # Check if it's GZIP compressed
            if content[:2] == b'\x1f\x8b':
                logger.debug("Decompressing GZIP content")
                content = gzip.decompress(content)
            
            # Try to decode as text
            encodings = ['utf-8', 'utf-16', 'utf-16-le', 'latin-1', 'iso-8859-1']
            
            for encoding in encodings:
                try:
                    text_content = content.decode(encoding)
                    # Verify it looks like CSV
                    if '\n' in text_content and (',' in text_content or '\t' in text_content):
                        logger.debug(f"Successfully decoded with {encoding}")
                        return text_content
                except UnicodeDecodeError:
                    continue
            
            # Try BASE64 decode if text decoding fails
            try:
                decoded = base64.b64decode(content)
                if decoded[:2] == b'\x1f\x8b':
                    decoded = gzip.decompress(decoded)
                return decoded.decode('utf-8')
            except:
                pass
            
            # Last resort: force UTF-8 with error ignore
            return content.decode('utf-8', errors='ignore')
            
        except Exception as e:
            logger.error("Failed to process content", error=str(e))
            return None

    def _parse_csv_to_dataframe(self, csv_content: str) -> Optional[pd.DataFrame]:
        """
        Parse CSV content to pandas DataFrame
        """
        try:
            # Try as regular CSV first
            df = pd.read_csv(io.StringIO(csv_content))
            return df
        except:
            try:
                # Try as TSV
                df = pd.read_csv(io.StringIO(csv_content), sep='\t')
                return df
            except Exception as e:
                logger.error("Failed to parse CSV", error=str(e))
                # Log first few lines for debugging
                lines = csv_content.split('\n')[:5]
                logger.debug("CSV preview", lines=lines)
                return None

    def _row_to_api_call(self, row: pd.Series, event_log_id: str, event_type: str) -> Optional[ApiCall]:
        """
        Convert a DataFrame row to ApiCall object
        """
        try:
            # Common fields
            data = {
                'request_id': self._safe_get(row, 'REQUEST_ID'),
                'event_log_id': event_log_id,
                'event_type': event_type,
                'organization_id': self._safe_get(row, 'ORGANIZATION_ID'),
                'user_id': self._safe_get(row, 'USER_ID'),
                'user_id_derived': self._safe_get(row, 'USER_ID_DERIVED'),
                'timestamp': self._parse_timestamp(self._safe_get(row, 'TIMESTAMP')),
                'timestamp_derived': self._parse_iso_timestamp(self._safe_get(row, 'TIMESTAMP_DERIVED')),
                'run_time': self._safe_int(row, 'RUN_TIME'),
                'cpu_time': self._safe_int(row, 'CPU_TIME'),
                'db_total_time': self._safe_int(row, 'DB_TOTAL_TIME'),
                'db_cpu_time': self._safe_int(row, 'DB_CPU_TIME'),
                'user_type': self._safe_get(row, 'USER_TYPE'),
                'request_status': self._safe_get(row, 'REQUEST_STATUS'),
                'session_key': self._safe_get(row, 'SESSION_KEY'),
                'login_key': self._safe_get(row, 'LOGIN_KEY'),
                'entity_name': self._safe_get(row, 'ENTITY_NAME'),
                'rows_processed': self._safe_decimal(row, 'ROWS_PROCESSED'),
                'number_fields': self._safe_decimal(row, 'NUMBER_FIELDS'),
                'db_blocks': self._safe_decimal(row, 'DB_BLOCKS'),
                'request_size': self._safe_int(row, 'REQUEST_SIZE'),
                'response_size': self._safe_int(row, 'RESPONSE_SIZE'),
                'connected_app_id': self._safe_get(row, 'CONNECTED_APP_ID'),
                'client_name': self._safe_get(row, 'CLIENT_NAME'),
                'client_ip': self._safe_get(row, 'CLIENT_IP'),
                'exception_message': self._safe_get(row, 'EXCEPTION_MESSAGE'),
                'query': self._safe_get(row, 'QUERY'),
                'uri_id_derived': self._safe_get(row, 'URI_ID_DERIVED')
            }
            
            # Event type specific fields
            if event_type == 'RestApi':
                data.update({
                    'uri': self._safe_get(row, 'URI'),
                    'method': self._safe_get(row, 'METHOD'),
                    'media_type': self._safe_get(row, 'MEDIA_TYPE'),
                    'status_code': self._safe_int(row, 'STATUS_CODE'),
                    'user_agent': self._safe_get(row, 'USER_AGENT')
                })
            elif event_type == 'API':
                data.update({
                    'uri': self._safe_get(row, 'URI'),
                    'method_name': self._safe_get(row, 'METHOD_NAME'),
                    'api_type': self._safe_get(row, 'API_TYPE'),
                    'api_version': self._safe_get(row, 'API_VERSION')
                })
            
            # Remove None values to avoid Pydantic validation issues
            data = {k: v for k, v in data.items() if v is not None}
            
            return ApiCall(**data)
            
        except Exception as e:
            logger.warning("Failed to create ApiCall from row", error=str(e), row_data=dict(row))
            return None

    def _safe_get(self, row: pd.Series, key: str) -> Optional[str]:
        """Safely get string value from row"""
        try:
            value = row.get(key)
            if pd.isna(value) or value == '' or value == '""':
                return None
            return str(value).strip()
        except:
            return None

    def _safe_int(self, row: pd.Series, key: str) -> Optional[int]:
        """Safely get integer value from row"""
        try:
            value = row.get(key)
            if pd.isna(value) or value == '':
                return None
            return int(float(value))
        except:
            return None

    def _safe_decimal(self, row: pd.Series, key: str) -> Optional[float]:
        """Safely get decimal value from row"""
        try:
            value = row.get(key)
            if pd.isna(value) or value == '':
                return None
            return float(value)
        except:
            return None

    def _parse_timestamp(self, timestamp_str: Optional[str]) -> Optional[datetime]:
        """Parse Salesforce timestamp format YYYYMMDDHHMMSS.sss"""
        if not timestamp_str:
            return None
        
        try:
            if '.' in timestamp_str and len(timestamp_str) >= 15:
                # Format: 20250812123215.543
                date_part = timestamp_str[:8]  # 20250812
                time_part = timestamp_str[8:14]  # 123215
                microsec_part = timestamp_str[15:18] if len(timestamp_str) > 15 else '000'
                
                year = int(date_part[:4])
                month = int(date_part[4:6])
                day = int(date_part[6:8])
                hour = int(time_part[:2])
                minute = int(time_part[2:4])
                second = int(time_part[4:6])
                microsecond = int(microsec_part.ljust(3, '0')) * 1000
                
                return datetime(year, month, day, hour, minute, second, microsecond)
            
            return None
        except:
            return None

    def _parse_iso_timestamp(self, timestamp_str: Optional[str]) -> Optional[datetime]:
        """Parse ISO timestamp format"""
        if not timestamp_str:
            return None
        
        try:
            if timestamp_str.endswith('Z'):
                return datetime.fromisoformat(timestamp_str.replace('Z', '+00:00'))
            elif 'T' in timestamp_str:
                return datetime.fromisoformat(timestamp_str)
            return None
        except:
            return None

    def _reset_stats(self):
        """Reset parsing statistics"""
        self.parsing_stats = {
            'total_records': 0,
            'successful_records': 0,
            'failed_records': 0,
            'parsing_errors': []
        }

    def get_parsing_stats(self) -> Dict[str, Any]:
        """Get parsing statistics"""
        return self.parsing_stats.copy()

    def create_download_record(self, event_log_id: str, event_type: str, 
                             content_size: int, api_calls: List[ApiCall]) -> EventLogFileDownload:
        """Create an EventLogFileDownload record"""
        return EventLogFileDownload(
            event_log_id=event_log_id,
            event_type=event_type,
            content_size=content_size,
            records_parsed=len(api_calls),
            parsing_errors=self.parsing_stats['failed_records'],
            processing_status='completed' if api_calls else 'failed'
        )


class BatchEventLogParser:
    """Batch processor for multiple Event Log Files"""
    
    def __init__(self):
        self.parser = EventLogParser()
        self.batch_stats = {
            'files_processed': 0,
            'total_records': 0,
            'successful_records': 0,
            'failed_records': 0,
            'processing_errors': []
        }

    def process_batch(self, event_logs: List[Dict[str, Any]]) -> List[ApiCall]:
        """
        Process a batch of Event Log Files
        
        Args:
            event_logs: List of event log dictionaries with keys:
                       'id', 'event_type', 'content'
        
        Returns:
            List of all ApiCall objects from all files
        """
        logger.info("Starting batch processing", batch_size=len(event_logs))
        
        all_api_calls = []
        self.batch_stats = {
            'files_processed': 0,
            'total_records': 0,
            'successful_records': 0,
            'failed_records': 0,
            'processing_errors': []
        }
        
        for event_log in event_logs:
            try:
                api_calls = self.parser.parse_csv_content(
                    content=event_log['content'],
                    event_log_id=event_log['id'],
                    event_type=event_log['event_type']
                )
                
                all_api_calls.extend(api_calls)
                self.batch_stats['files_processed'] += 1
                
                # Update batch stats
                parser_stats = self.parser.get_parsing_stats()
                self.batch_stats['total_records'] += parser_stats['total_records']
                self.batch_stats['successful_records'] += parser_stats['successful_records']
                self.batch_stats['failed_records'] += parser_stats['failed_records']
                
            except Exception as e:
                self.batch_stats['processing_errors'].append({
                    'event_log_id': event_log['id'],
                    'error': str(e)
                })
                logger.error(
                    "Failed to process event log",
                    event_log_id=event_log['id'],
                    error=str(e)
                )
        
        logger.info(
            "Batch processing completed",
            files_processed=self.batch_stats['files_processed'],
            total_records=self.batch_stats['total_records'],
            successful_records=self.batch_stats['successful_records'],
            failed_records=self.batch_stats['failed_records']
        )
        
        return all_api_calls

    def get_batch_stats(self) -> Dict[str, Any]:
        """Get batch processing statistics"""
        return self.batch_stats.copy()