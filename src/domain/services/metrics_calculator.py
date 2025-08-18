"""Domain service for calculating business metrics."""

from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass
from collections import defaultdict
import statistics

from ..entities.event_log import EventLog
from ..entities.api_call import ApiCall
from ..entities.processing_run import ProcessingRun, ProcessingMetrics
from ..value_objects.event_type import EventType
from ..value_objects.processing_status import ProcessingStatus


@dataclass
class PerformanceMetrics:
    """Performance metrics for a time period."""
    total_requests: int
    successful_requests: int
    failed_requests: int
    avg_response_time_ms: float
    p50_response_time_ms: float
    p95_response_time_ms: float
    p99_response_time_ms: float
    error_rate: float
    throughput_per_second: float
    

@dataclass
class BusinessMetrics:
    """Business-level metrics."""
    total_api_calls: int
    unique_users: int
    unique_organizations: int
    api_calls_by_type: Dict[str, int]
    api_calls_by_endpoint: Dict[str, int]
    peak_hour: int
    peak_load: int
    data_volume_mb: float


@dataclass
class ProcessingEfficiencyMetrics:
    """Metrics about processing efficiency."""
    total_logs_processed: int
    successful_logs: int
    failed_logs: int
    retry_logs: int
    avg_processing_time_ms: float
    total_processing_time_hours: float
    records_per_second: float
    success_rate: float
    retry_rate: float
    error_patterns: Dict[str, int]


class MetricsCalculator:
    """
    Domain service for calculating various business and technical metrics.
    Contains complex metric calculation logic that spans multiple entities.
    """
    
    # Business constants
    SLOW_REQUEST_THRESHOLD_MS = 1000
    ERROR_RATE_ALERT_THRESHOLD = 0.05  # 5%
    MIN_SAMPLE_SIZE = 10
    
    def calculate_performance_metrics(
        self,
        api_calls: List[ApiCall],
        time_window_minutes: int = 60
    ) -> PerformanceMetrics:
        """
        Calculate performance metrics for API calls.
        
        Args:
            api_calls: List of API calls to analyze
            time_window_minutes: Time window for rate calculations
            
        Returns:
            PerformanceMetrics with calculated values
        """
        if not api_calls:
            return PerformanceMetrics(
                total_requests=0,
                successful_requests=0,
                failed_requests=0,
                avg_response_time_ms=0.0,
                p50_response_time_ms=0.0,
                p95_response_time_ms=0.0,
                p99_response_time_ms=0.0,
                error_rate=0.0,
                throughput_per_second=0.0
            )
        
        # Count requests
        total_requests = len(api_calls)
        successful_requests = sum(1 for call in api_calls if call.is_successful())
        failed_requests = total_requests - successful_requests
        
        # Response times
        response_times = [call.response_time_ms for call in api_calls]
        response_times.sort()
        
        # Calculate percentiles
        avg_response_time = statistics.mean(response_times)
        p50 = self._calculate_percentile(response_times, 50)
        p95 = self._calculate_percentile(response_times, 95)
        p99 = self._calculate_percentile(response_times, 99)
        
        # Error rate
        error_rate = failed_requests / total_requests if total_requests > 0 else 0.0
        
        # Throughput
        time_window_seconds = time_window_minutes * 60
        throughput = total_requests / time_window_seconds if time_window_seconds > 0 else 0.0
        
        return PerformanceMetrics(
            total_requests=total_requests,
            successful_requests=successful_requests,
            failed_requests=failed_requests,
            avg_response_time_ms=avg_response_time,
            p50_response_time_ms=p50,
            p95_response_time_ms=p95,
            p99_response_time_ms=p99,
            error_rate=error_rate,
            throughput_per_second=throughput
        )
    
    def calculate_business_metrics(
        self,
        api_calls: List[ApiCall],
        event_logs: List[EventLog]
    ) -> BusinessMetrics:
        """
        Calculate business-level metrics.
        
        Args:
            api_calls: List of API calls
            event_logs: List of event logs
            
        Returns:
            BusinessMetrics with calculated values
        """
        if not api_calls:
            return BusinessMetrics(
                total_api_calls=0,
                unique_users=0,
                unique_organizations=0,
                api_calls_by_type={},
                api_calls_by_endpoint={},
                peak_hour=0,
                peak_load=0,
                data_volume_mb=0.0
            )
        
        # Basic counts
        total_api_calls = len(api_calls)
        unique_users = len(set(call.user_id for call in api_calls if call.user_id))
        unique_orgs = len(set(call.organization_id for call in api_calls if call.organization_id))
        
        # API calls by type
        calls_by_type = defaultdict(int)
        for call in api_calls:
            call_type = call.method if call.method else 'UNKNOWN'
            calls_by_type[call_type] += 1
        
        # API calls by endpoint
        calls_by_endpoint = defaultdict(int)
        for call in api_calls:
            endpoint = call.get_normalized_endpoint()
            calls_by_endpoint[endpoint] += 1
        
        # Peak hour analysis
        calls_by_hour = defaultdict(int)
        for call in api_calls:
            hour = call.timestamp.hour if call.timestamp else 0
            calls_by_hour[hour] += 1
        
        peak_hour = max(calls_by_hour.keys(), key=lambda h: calls_by_hour[h]) if calls_by_hour else 0
        peak_load = calls_by_hour[peak_hour] if calls_by_hour else 0
        
        # Data volume
        data_volume_bytes = sum(log.file_size for log in event_logs)
        data_volume_mb = data_volume_bytes / (1024 * 1024)
        
        return BusinessMetrics(
            total_api_calls=total_api_calls,
            unique_users=unique_users,
            unique_organizations=unique_orgs,
            api_calls_by_type=dict(calls_by_type),
            api_calls_by_endpoint=dict(calls_by_endpoint),
            peak_hour=peak_hour,
            peak_load=peak_load,
            data_volume_mb=data_volume_mb
        )
    
    def calculate_processing_efficiency(
        self,
        processing_runs: List[ProcessingRun]
    ) -> ProcessingEfficiencyMetrics:
        """
        Calculate processing efficiency metrics.
        
        Args:
            processing_runs: List of processing runs to analyze
            
        Returns:
            ProcessingEfficiencyMetrics with calculated values
        """
        if not processing_runs:
            return ProcessingEfficiencyMetrics(
                total_logs_processed=0,
                successful_logs=0,
                failed_logs=0,
                retry_logs=0,
                avg_processing_time_ms=0.0,
                total_processing_time_hours=0.0,
                records_per_second=0.0,
                success_rate=0.0,
                retry_rate=0.0,
                error_patterns={}
            )
        
        # Aggregate metrics
        total_logs = 0
        successful_logs = 0
        failed_logs = 0
        retry_logs = 0
        processing_times = []
        error_patterns = defaultdict(int)
        
        for run in processing_runs:
            metrics = run.get_metrics()
            total_logs += metrics.total_items
            successful_logs += metrics.processed_items
            failed_logs += metrics.failed_items
            
            # Count retries
            if run.retry_count > 0:
                retry_logs += metrics.total_items
            
            # Processing time
            if run.end_time and run.start_time:
                duration_ms = (run.end_time - run.start_time).total_seconds() * 1000
                processing_times.append(duration_ms)
            
            # Error patterns
            for error in run.errors:
                error_type = self._categorize_error(error)
                error_patterns[error_type] += 1
        
        # Calculate derived metrics
        avg_processing_time = statistics.mean(processing_times) if processing_times else 0.0
        total_processing_hours = sum(processing_times) / (1000 * 3600) if processing_times else 0.0
        
        # Calculate rates
        success_rate = successful_logs / total_logs if total_logs > 0 else 0.0
        retry_rate = retry_logs / total_logs if total_logs > 0 else 0.0
        
        # Records per second
        total_records = sum(run.get_metrics().processed_items for run in processing_runs)
        total_time_seconds = sum(processing_times) / 1000 if processing_times else 1
        records_per_second = total_records / total_time_seconds if total_time_seconds > 0 else 0.0
        
        return ProcessingEfficiencyMetrics(
            total_logs_processed=total_logs,
            successful_logs=successful_logs,
            failed_logs=failed_logs,
            retry_logs=retry_logs,
            avg_processing_time_ms=avg_processing_time,
            total_processing_time_hours=total_processing_hours,
            records_per_second=records_per_second,
            success_rate=success_rate,
            retry_rate=retry_rate,
            error_patterns=dict(error_patterns)
        )
    
    def identify_performance_anomalies(
        self,
        api_calls: List[ApiCall],
        baseline_metrics: PerformanceMetrics
    ) -> List[Dict[str, Any]]:
        """
        Identify performance anomalies compared to baseline.
        
        Args:
            api_calls: Recent API calls to analyze
            baseline_metrics: Baseline metrics for comparison
            
        Returns:
            List of identified anomalies
        """
        anomalies = []
        current_metrics = self.calculate_performance_metrics(api_calls)
        
        # Response time anomaly
        if current_metrics.avg_response_time_ms > baseline_metrics.avg_response_time_ms * 2:
            anomalies.append({
                'type': 'HIGH_RESPONSE_TIME',
                'severity': 'HIGH',
                'current_value': current_metrics.avg_response_time_ms,
                'baseline_value': baseline_metrics.avg_response_time_ms,
                'description': 'Response time is 2x higher than baseline'
            })
        
        # Error rate anomaly
        if current_metrics.error_rate > baseline_metrics.error_rate + 0.05:
            anomalies.append({
                'type': 'HIGH_ERROR_RATE',
                'severity': 'CRITICAL',
                'current_value': current_metrics.error_rate,
                'baseline_value': baseline_metrics.error_rate,
                'description': 'Error rate increased by more than 5%'
            })
        
        # Throughput anomaly
        if current_metrics.throughput_per_second < baseline_metrics.throughput_per_second * 0.5:
            anomalies.append({
                'type': 'LOW_THROUGHPUT',
                'severity': 'MEDIUM',
                'current_value': current_metrics.throughput_per_second,
                'baseline_value': baseline_metrics.throughput_per_second,
                'description': 'Throughput dropped below 50% of baseline'
            })
        
        return anomalies
    
    def calculate_sla_compliance(
        self,
        api_calls: List[ApiCall],
        sla_requirements: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Calculate SLA compliance metrics.
        
        Args:
            api_calls: API calls to analyze
            sla_requirements: SLA requirements configuration
            
        Returns:
            SLA compliance report
        """
        if not api_calls:
            return {
                'compliant': True,
                'availability': 100.0,
                'performance': 100.0,
                'violations': []
            }
        
        violations = []
        
        # Default SLA requirements
        max_response_time_ms = sla_requirements.get('max_response_time_ms', 1000)
        min_availability = sla_requirements.get('min_availability', 99.9)
        max_error_rate = sla_requirements.get('max_error_rate', 0.01)
        
        # Calculate actual metrics
        metrics = self.calculate_performance_metrics(api_calls)
        
        # Check response time SLA
        slow_requests = sum(
            1 for call in api_calls 
            if call.response_time_ms > max_response_time_ms
        )
        performance_compliance = (len(api_calls) - slow_requests) / len(api_calls) * 100
        
        if performance_compliance < min_availability:
            violations.append({
                'type': 'PERFORMANCE',
                'expected': f">= {min_availability}%",
                'actual': f"{performance_compliance:.2f}%",
                'severity': 'HIGH'
            })
        
        # Check availability SLA
        availability = (1 - metrics.error_rate) * 100
        if availability < min_availability:
            violations.append({
                'type': 'AVAILABILITY',
                'expected': f">= {min_availability}%",
                'actual': f"{availability:.2f}%",
                'severity': 'CRITICAL'
            })
        
        # Check error rate SLA
        if metrics.error_rate > max_error_rate:
            violations.append({
                'type': 'ERROR_RATE',
                'expected': f"<= {max_error_rate * 100}%",
                'actual': f"{metrics.error_rate * 100:.2f}%",
                'severity': 'HIGH'
            })
        
        return {
            'compliant': len(violations) == 0,
            'availability': availability,
            'performance': performance_compliance,
            'violations': violations,
            'metrics': {
                'avg_response_time_ms': metrics.avg_response_time_ms,
                'p99_response_time_ms': metrics.p99_response_time_ms,
                'error_rate': metrics.error_rate,
                'throughput': metrics.throughput_per_second
            }
        }
    
    # Private helper methods
    
    def _calculate_percentile(self, sorted_values: List[float], percentile: int) -> float:
        """Calculate percentile from sorted values."""
        if not sorted_values:
            return 0.0
        
        index = int(len(sorted_values) * percentile / 100)
        if index >= len(sorted_values):
            index = len(sorted_values) - 1
        
        return sorted_values[index]
    
    def _categorize_error(self, error_message: str) -> str:
        """Categorize error message for pattern analysis."""
        error_lower = error_message.lower()
        
        if 'timeout' in error_lower:
            return 'TIMEOUT'
        elif 'connection' in error_lower:
            return 'CONNECTION'
        elif 'authentication' in error_lower or 'unauthorized' in error_lower:
            return 'AUTH'
        elif 'rate limit' in error_lower:
            return 'RATE_LIMIT'
        elif 'validation' in error_lower:
            return 'VALIDATION'
        elif 'not found' in error_lower or '404' in error_message:
            return 'NOT_FOUND'
        else:
            return 'OTHER'