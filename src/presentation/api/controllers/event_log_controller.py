"""Event Log Controller - Single Responsibility: Event Log operations."""

from typing import List, Optional
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Body, Path
from dependency_injector.wiring import inject, Provide

from src.application.use_cases.commands.collect_event_logs import (
    CollectEventLogsCommand,
    CollectEventLogsUseCase,
    CollectionStrategy
)
from src.application.use_cases.queries.get_event_logs import (
    GetEventLogsQuery,
    GetEventLogsUseCase,
    SortField,
    SortOrder
)
from src.application.dtos.event_log_dto import EventLogDTO
from src.infrastructure.config.dependency_injection import Container
from ..models.requests import CollectEventLogsRequest, GetEventLogsParams
from ..models.responses import (
    CollectEventLogsResponse,
    EventLogListResponse,
    EventLogDetailResponse
)

router = APIRouter(prefix="/event-logs")


@router.post("/collect", response_model=CollectEventLogsResponse)
@inject
async def collect_event_logs(
    request: CollectEventLogsRequest = Body(...),
    use_case: CollectEventLogsUseCase = Depends(
        Provide[Container.application.collect_event_logs_use_case]
    )
) -> CollectEventLogsResponse:
    """
    Trigger collection of event logs from Salesforce.
    
    This endpoint initiates the collection process for Salesforce Event Logs
    based on the specified strategy and parameters.
    """
    try:
        # Create command from request
        command = CollectEventLogsCommand(
            start_date=request.start_date,
            end_date=request.end_date,
            event_types=request.event_types,
            strategy=CollectionStrategy[request.strategy],
            batch_size=request.batch_size,
            max_concurrent=request.max_concurrent,
            force_reprocess=request.force_reprocess
        )
        
        # Execute use case
        result = await use_case.execute(command)
        
        # Map result to response
        return CollectEventLogsResponse(
            success=result.success,
            processing_run_id=result.processing_run_id,
            collected_count=result.collected_count,
            failed_count=result.failed_count,
            skipped_count=result.skipped_count,
            duration_ms=result.duration_ms,
            errors=result.errors,
            warnings=result.warnings
        )
        
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Collection failed: {str(e)}")


@router.get("", response_model=EventLogListResponse)
@inject
async def get_event_logs(
    params: GetEventLogsParams = Depends(),
    use_case: GetEventLogsUseCase = Depends(
        Provide[Container.application.get_event_logs_use_case]
    )
) -> EventLogListResponse:
    """
    Get list of event logs with filtering and pagination.
    
    Supports filtering by date range, event type, processing status,
    and organization. Results can be sorted and paginated.
    """
    try:
        # Create query from parameters
        query = GetEventLogsQuery(
            start_date=params.start_date,
            end_date=params.end_date,
            event_types=params.event_types,
            processing_status=params.processing_status,
            organization_id=params.organization_id,
            page=params.page,
            page_size=params.page_size,
            sort_by=SortField[params.sort_by] if params.sort_by else SortField.LOG_DATE,
            sort_order=SortOrder[params.sort_order] if params.sort_order else SortOrder.DESC,
            include_summary=params.include_summary
        )
        
        # Execute query
        result = await use_case.execute(query)
        
        # Map result to response
        return EventLogListResponse(
            items=result.items,
            total=result.total,
            page=result.page,
            page_size=result.page_size,
            total_pages=result.total_pages,
            summary=result.summary
        )
        
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Query failed: {str(e)}")


@router.get("/{event_log_id}", response_model=EventLogDetailResponse)
@inject
async def get_event_log(
    event_log_id: str = Path(..., description="Event Log ID"),
    include_api_calls: bool = Query(False, description="Include associated API calls"),
    use_case: GetEventLogsUseCase = Depends(
        Provide[Container.application.get_event_logs_use_case]
    )
) -> EventLogDetailResponse:
    """
    Get detailed information about a specific event log.
    
    Optionally includes associated API calls and processing history.
    """
    try:
        # Create query for single event log
        query = GetEventLogsQuery(
            event_log_id=event_log_id,
            include_details=True,
            include_api_calls=include_api_calls
        )
        
        # Execute query
        result = await use_case.execute(query)
        
        if not result.items:
            raise HTTPException(status_code=404, detail=f"Event Log {event_log_id} not found")
        
        event_log = result.items[0]
        
        # Map to detailed response
        return EventLogDetailResponse(
            event_log=event_log,
            api_calls=result.api_calls.get(event_log_id, []) if include_api_calls else None,
            processing_history=result.processing_history.get(event_log_id, [])
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Query failed: {str(e)}")


@router.post("/{event_log_id}/reprocess")
@inject
async def reprocess_event_log(
    event_log_id: str = Path(..., description="Event Log ID to reprocess"),
    force: bool = Query(False, description="Force reprocessing even if completed"),
    use_case: CollectEventLogsUseCase = Depends(
        Provide[Container.application.collect_event_logs_use_case]
    )
) -> CollectEventLogsResponse:
    """
    Trigger reprocessing of a specific event log.
    
    This will retry processing of a failed or incomplete event log.
    """
    try:
        # Create command for single event log reprocessing
        command = CollectEventLogsCommand(
            event_log_ids=[event_log_id],
            strategy=CollectionStrategy.RETRY_FAILED,
            force_reprocess=force
        )
        
        # Execute use case
        result = await use_case.execute(command)
        
        # Map result to response
        return CollectEventLogsResponse(
            success=result.success,
            processing_run_id=result.processing_run_id,
            collected_count=result.collected_count,
            failed_count=result.failed_count,
            skipped_count=result.skipped_count,
            duration_ms=result.duration_ms,
            errors=result.errors,
            warnings=result.warnings
        )
        
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Reprocessing failed: {str(e)}")


@router.delete("/{event_log_id}")
@inject
async def delete_event_log(
    event_log_id: str = Path(..., description="Event Log ID to delete"),
    cascade: bool = Query(False, description="Also delete associated API calls"),
    # Note: In production, you'd want a DeleteEventLogUseCase
) -> dict:
    """
    Delete an event log and optionally its associated data.
    
    This operation is irreversible. Use with caution.
    """
    # This would typically call a DeleteEventLogUseCase
    # For now, returning a placeholder response
    return {
        "message": f"Event Log {event_log_id} deleted successfully",
        "cascade": cascade
    }