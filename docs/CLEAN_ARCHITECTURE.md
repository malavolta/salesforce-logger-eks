# 🏛️ Clean Architecture Implementation Guide

## Introducción

Este documento describe la implementación de Clean Architecture en el proyecto SalesforceLogs-kubernetes, siguiendo los principios de Robert C. Martin (Uncle Bob) y las mejores prácticas de Domain-Driven Design (DDD).

## 🎯 Principios Fundamentales

### La Regla de Dependencia

Las dependencias del código fuente **solo pueden apuntar hacia adentro**. Nada en un círculo interno puede saber algo sobre algo en un círculo externo.

```
┌─────────────────────────────────────┐
│          Frameworks & Drivers       │ ← Detalles
│  ┌─────────────────────────────┐   │
│  │    Interface Adapters        │   │
│  │  ┌─────────────────────┐    │   │
│  │  │   Application Layer  │    │   │
│  │  │  ┌─────────────┐    │    │   │
│  │  │  │   Domain    │    │    │   │ ← Políticas
│  │  │  │    Core     │    │    │   │   de Negocio
│  │  │  └─────────────┘    │    │   │
│  │  └─────────────────────┘    │   │
│  └─────────────────────────────┐   │
└─────────────────────────────────────┘
```

## 📁 Estructura de Proyecto

```
src/
├── domain/                          # Capa de Dominio (Core)
│   ├── entities/                   # Entidades de negocio
│   │   ├── __init__.py
│   │   ├── event_log.py           # Entidad EventLog
│   │   ├── api_call.py            # Entidad ApiCall
│   │   └── processing_run.py      # Aggregate Root
│   │
│   ├── value_objects/              # Objetos de valor inmutables
│   │   ├── __init__.py
│   │   ├── event_type.py          # Enum de tipos de evento
│   │   ├── log_date.py            # Fecha con validación
│   │   └── request_id.py          # ID único de request
│   │
│   ├── repositories/               # Interfaces de repositorios
│   │   ├── __init__.py
│   │   ├── base.py                # Repositorio base abstracto
│   │   ├── event_log_repository.py
│   │   └── api_call_repository.py
│   │
│   ├── services/                   # Servicios de dominio
│   │   ├── __init__.py
│   │   ├── log_processor.py       # Procesamiento de logs
│   │   ├── metrics_calculator.py  # Cálculo de métricas
│   │   └── validator.py           # Validaciones de negocio
│   │
│   ├── events/                     # Domain Events
│   │   ├── __init__.py
│   │   ├── event_log_collected.py
│   │   └── processing_completed.py
│   │
│   └── exceptions/                 # Excepciones de dominio
│       ├── __init__.py
│       └── domain_exceptions.py
│
├── application/                     # Capa de Aplicación
│   ├── use_cases/                 # Casos de uso (Commands/Queries)
│   │   ├── __init__.py
│   │   ├── commands/
│   │   │   ├── collect_event_logs.py
│   │   │   ├── process_api_calls.py
│   │   │   └── generate_metrics.py
│   │   └── queries/
│   │       ├── get_event_logs.py
│   │       ├── get_metrics.py
│   │       └── get_processing_status.py
│   │
│   ├── dtos/                       # Data Transfer Objects
│   │   ├── __init__.py
│   │   ├── event_log_dto.py
│   │   ├── api_call_dto.py
│   │   └── metrics_dto.py
│   │
│   ├── mappers/                    # Mappers DTO <-> Domain
│   │   ├── __init__.py
│   │   └── event_log_mapper.py
│   │
│   ├── services/                   # Servicios de aplicación
│   │   ├── __init__.py
│   │   ├── event_orchestrator.py
│   │   └── notification_service.py
│   │
│   └── interfaces/                 # Puertos para adapters
│       ├── __init__.py
│       ├── salesforce_port.py
│       ├── metrics_port.py
│       └── notification_port.py
│
├── infrastructure/                  # Capa de Infraestructura
│   ├── adapters/                   # Adapters externos
│   │   ├── __init__.py
│   │   ├── salesforce/
│   │   │   ├── salesforce_adapter.py
│   │   │   └── salesforce_client.py
│   │   ├── prometheus/
│   │   │   └── prometheus_adapter.py
│   │   └── filesystem/
│   │       └── file_adapter.py
│   │
│   ├── persistence/                # Persistencia de datos
│   │   ├── __init__.py
│   │   ├── postgres/
│   │   │   ├── connection.py
│   │   │   ├── repositories/
│   │   │   │   ├── postgres_event_log_repo.py
│   │   │   │   └── postgres_api_call_repo.py
│   │   │   └── migrations/
│   │   │       └── alembic/
│   │   └── redis/
│   │       └── cache_repository.py
│   │
│   ├── config/                     # Configuración
│   │   ├── __init__.py
│   │   ├── settings.py
│   │   ├── dependency_injection.py
│   │   └── feature_flags.py
│   │
│   └── external/                   # Servicios externos
│       ├── __init__.py
│       ├── circuit_breaker.py
│       └── retry_policy.py
│
└── presentation/                    # Capa de Presentación
    ├── api/                        # REST API
    │   ├── __init__.py
    │   ├── app.py                 # FastAPI app
    │   ├── controllers/
    │   │   ├── __init__.py
    │   │   ├── event_log_controller.py
    │   │   ├── metrics_controller.py
    │   │   └── health_controller.py
    │   ├── middleware/
    │   │   ├── __init__.py
    │   │   ├── error_handler.py
    │   │   ├── authentication.py
    │   │   └── rate_limiter.py
    │   └── validators/
    │       └── request_validator.py
    │
    ├── cli/                        # Command Line Interface
    │   ├── __init__.py
    │   └── commands/
    │       ├── collect.py
    │       └── report.py
    │
    ├── schedulers/                 # Jobs programados
    │   ├── __init__.py
    │   └── event_log_scheduler.py
    │
    └── graphql/                    # GraphQL (opcional)
        ├── __init__.py
        ├── schema.py
        └── resolvers.py
```

## 🔨 Implementación por Capas

### 1. Domain Layer (Núcleo)

La capa más interna, contiene la lógica de negocio pura sin dependencias externas.

#### Entity Example

```python
# domain/entities/event_log.py
from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from domain.value_objects.event_type import EventType
from domain.value_objects.processing_status import ProcessingStatus
from domain.exceptions.domain_exceptions import InvalidStateTransition

@dataclass
class EventLog:
    """
    Entidad de dominio que representa un log de evento de Salesforce.
    Contiene lógica de negocio y reglas de validación.
    """
    id: str
    event_type: EventType
    log_date: datetime
    file_size: int
    processing_status: ProcessingStatus
    records_count: Optional[int] = None
    error_message: Optional[str] = None
    
    def __post_init__(self):
        """Validaciones después de la inicialización"""
        self._validate_invariants()
    
    def _validate_invariants(self):
        """Reglas de negocio que siempre deben cumplirse"""
        if self.file_size < 0:
            raise ValueError("File size cannot be negative")
        
        if self.records_count is not None and self.records_count < 0:
            raise ValueError("Records count cannot be negative")
    
    def start_processing(self) -> None:
        """Transición de estado a procesando"""
        if self.processing_status != ProcessingStatus.PENDING:
            raise InvalidStateTransition(
                f"Cannot start processing from {self.processing_status}"
            )
        self.processing_status = ProcessingStatus.PROCESSING
    
    def complete_processing(self, records_count: int) -> None:
        """Marcar como completado con el conteo de registros"""
        if self.processing_status != ProcessingStatus.PROCESSING:
            raise InvalidStateTransition(
                f"Cannot complete from {self.processing_status}"
            )
        self.processing_status = ProcessingStatus.COMPLETED
        self.records_count = records_count
    
    def fail_processing(self, error: str) -> None:
        """Marcar como fallido con mensaje de error"""
        self.processing_status = ProcessingStatus.FAILED
        self.error_message = error
    
    def can_be_reprocessed(self) -> bool:
        """Regla de negocio: ¿puede reprocesarse?"""
        return self.processing_status in [
            ProcessingStatus.FAILED,
            ProcessingStatus.PENDING
        ]
    
    def is_large_file(self, threshold_mb: int = 100) -> bool:
        """Regla de negocio: ¿es un archivo grande?"""
        return self.file_size > threshold_mb * 1024 * 1024
```

#### Value Object Example

```python
# domain/value_objects/event_type.py
from enum import Enum
from dataclasses import dataclass

class EventTypeEnum(Enum):
    """Tipos de eventos soportados de Salesforce"""
    API = "API"
    APEX_EXECUTION = "ApexExecution"
    APEX_TRIGGER = "ApexTrigger"
    LOGIN = "Login"
    LOGOUT = "Logout"
    REST_API = "RestApi"
    REPORT = "Report"
    DASHBOARD = "Dashboard"
    
    @classmethod
    def is_valid(cls, value: str) -> bool:
        """Validar si el tipo de evento es válido"""
        return value in cls._value2member_map_

@dataclass(frozen=True)
class EventType:
    """Value Object inmutable para tipo de evento"""
    value: EventTypeEnum
    
    def __post_init__(self):
        if not isinstance(self.value, EventTypeEnum):
            raise ValueError(f"Invalid event type: {self.value}")
    
    def is_api_related(self) -> bool:
        """¿Es un evento relacionado con API?"""
        return self.value in [
            EventTypeEnum.API,
            EventTypeEnum.REST_API
        ]
    
    def requires_special_processing(self) -> bool:
        """¿Requiere procesamiento especial?"""
        return self.value in [
            EventTypeEnum.APEX_EXECUTION,
            EventTypeEnum.APEX_TRIGGER
        ]
```

#### Repository Interface

```python
# domain/repositories/event_log_repository.py
from abc import ABC, abstractmethod
from typing import List, Optional
from datetime import datetime
from domain.entities.event_log import EventLog
from domain.value_objects.processing_status import ProcessingStatus

class IEventLogRepository(ABC):
    """
    Interface del repositorio de EventLog.
    Define el contrato sin implementación.
    """
    
    @abstractmethod
    async def save(self, event_log: EventLog) -> None:
        """Guardar un event log"""
        pass
    
    @abstractmethod
    async def find_by_id(self, event_log_id: str) -> Optional[EventLog]:
        """Buscar por ID"""
        pass
    
    @abstractmethod
    async def find_by_status(
        self, status: ProcessingStatus
    ) -> List[EventLog]:
        """Buscar por estado de procesamiento"""
        pass
    
    @abstractmethod
    async def find_by_date_range(
        self, start: datetime, end: datetime
    ) -> List[EventLog]:
        """Buscar por rango de fechas"""
        pass
    
    @abstractmethod
    async def update(self, event_log: EventLog) -> None:
        """Actualizar un event log existente"""
        pass
    
    @abstractmethod
    async def delete(self, event_log_id: str) -> bool:
        """Eliminar un event log"""
        pass
```

### 2. Application Layer

Orquesta el flujo de datos y coordina las actividades del dominio.

#### Use Case Example

```python
# application/use_cases/commands/collect_event_logs.py
from dataclasses import dataclass
from typing import List, Optional
from datetime import datetime
import uuid

from domain.repositories.event_log_repository import IEventLogRepository
from application.interfaces.salesforce_port import ISalesforcePort
from application.dtos.event_log_dto import EventLogDTO
from domain.entities.event_log import EventLog
from domain.value_objects.event_type import EventType, EventTypeEnum
from domain.value_objects.processing_status import ProcessingStatus

@dataclass
class CollectEventLogsCommand:
    """Command con los datos necesarios para la operación"""
    target_date: datetime
    event_types: List[str]
    force_reprocess: bool = False
    batch_size: int = 100

@dataclass
class CollectEventLogsResult:
    """Resultado de la operación"""
    success: bool
    processing_run_id: str
    events_collected: int
    events_skipped: int
    errors: List[str]

class CollectEventLogsUseCase:
    """
    Caso de uso para recolectar logs de eventos de Salesforce.
    Orquesta pero no contiene lógica de negocio.
    """
    
    def __init__(
        self,
        event_log_repository: IEventLogRepository,
        salesforce_port: ISalesforcePort,
        logger
    ):
        self._repository = event_log_repository
        self._salesforce = salesforce_port
        self._logger = logger
    
    async def execute(
        self, command: CollectEventLogsCommand
    ) -> CollectEventLogsResult:
        """Ejecutar el caso de uso"""
        processing_run_id = str(uuid.uuid4())
        self._logger.info(
            f"Starting collection run {processing_run_id}",
            date=command.target_date,
            types=command.event_types
        )
        
        try:
            # 1. Obtener logs desde Salesforce
            raw_logs = await self._salesforce.fetch_event_logs(
                date=command.target_date,
                event_types=command.event_types
            )
            
            # 2. Convertir a entidades de dominio
            event_logs = self._to_domain_entities(raw_logs)
            
            # 3. Aplicar reglas de negocio
            if not command.force_reprocess:
                # Filtrar logs ya procesados
                existing = await self._repository.find_by_date_range(
                    start=command.target_date,
                    end=command.target_date
                )
                existing_ids = {log.id for log in existing}
                event_logs = [
                    log for log in event_logs 
                    if log.id not in existing_ids or log.can_be_reprocessed()
                ]
            
            # 4. Guardar en repositorio
            saved_count = 0
            skipped_count = 0
            errors = []
            
            for event_log in event_logs:
                try:
                    # Verificar si ya existe
                    existing = await self._repository.find_by_id(event_log.id)
                    if existing and not command.force_reprocess:
                        skipped_count += 1
                        continue
                    
                    # Guardar o actualizar
                    if existing:
                        await self._repository.update(event_log)
                    else:
                        await self._repository.save(event_log)
                    saved_count += 1
                    
                except Exception as e:
                    errors.append(f"Failed to save {event_log.id}: {str(e)}")
                    self._logger.error(
                        f"Failed to save event log",
                        event_log_id=event_log.id,
                        error=str(e)
                    )
            
            # 5. Retornar resultado
            return CollectEventLogsResult(
                success=len(errors) == 0,
                processing_run_id=processing_run_id,
                events_collected=saved_count,
                events_skipped=skipped_count,
                errors=errors
            )
            
        except Exception as e:
            self._logger.error(
                f"Collection run failed",
                run_id=processing_run_id,
                error=str(e)
            )
            return CollectEventLogsResult(
                success=False,
                processing_run_id=processing_run_id,
                events_collected=0,
                events_skipped=0,
                errors=[str(e)]
            )
    
    def _to_domain_entities(self, raw_logs: List[dict]) -> List[EventLog]:
        """Convertir datos raw a entidades de dominio"""
        entities = []
        for raw in raw_logs:
            try:
                event_type = EventType(
                    EventTypeEnum[raw['EventType'].upper().replace(' ', '_')]
                )
                
                entity = EventLog(
                    id=raw['Id'],
                    event_type=event_type,
                    log_date=datetime.fromisoformat(raw['LogDate']),
                    file_size=raw.get('LogFileLength', 0),
                    processing_status=ProcessingStatus.PENDING
                )
                entities.append(entity)
            except Exception as e:
                self._logger.warning(
                    f"Failed to convert raw log to entity",
                    raw_id=raw.get('Id'),
                    error=str(e)
                )
        return entities
```

### 3. Infrastructure Layer

Implementaciones concretas de las interfaces definidas en capas superiores.

#### Repository Implementation

```python
# infrastructure/persistence/postgres/repositories/postgres_event_log_repo.py
import asyncpg
from typing import List, Optional
from datetime import datetime

from domain.entities.event_log import EventLog
from domain.repositories.event_log_repository import IEventLogRepository
from domain.value_objects.processing_status import ProcessingStatus
from domain.value_objects.event_type import EventType, EventTypeEnum

class PostgresEventLogRepository(IEventLogRepository):
    """
    Implementación concreta del repositorio usando PostgreSQL.
    """
    
    def __init__(self, db_pool: asyncpg.Pool):
        self._pool = db_pool
    
    async def save(self, event_log: EventLog) -> None:
        """Guardar un event log en PostgreSQL"""
        async with self._pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO event_logs (
                    id, event_type, log_date, file_size,
                    processing_status, records_count, error_message
                ) VALUES ($1, $2, $3, $4, $5, $6, $7)
                """,
                event_log.id,
                event_log.event_type.value.value,
                event_log.log_date,
                event_log.file_size,
                event_log.processing_status.value,
                event_log.records_count,
                event_log.error_message
            )
    
    async def find_by_id(self, event_log_id: str) -> Optional[EventLog]:
        """Buscar por ID"""
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT * FROM event_logs WHERE id = $1",
                event_log_id
            )
            return self._to_entity(row) if row else None
    
    async def find_by_status(
        self, status: ProcessingStatus
    ) -> List[EventLog]:
        """Buscar por estado"""
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT * FROM event_logs WHERE processing_status = $1",
                status.value
            )
            return [self._to_entity(row) for row in rows]
    
    async def find_by_date_range(
        self, start: datetime, end: datetime
    ) -> List[EventLog]:
        """Buscar por rango de fechas"""
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT * FROM event_logs 
                WHERE log_date >= $1 AND log_date <= $2
                ORDER BY log_date DESC
                """,
                start, end
            )
            return [self._to_entity(row) for row in rows]
    
    async def update(self, event_log: EventLog) -> None:
        """Actualizar un event log"""
        async with self._pool.acquire() as conn:
            await conn.execute(
                """
                UPDATE event_logs SET
                    event_type = $2,
                    log_date = $3,
                    file_size = $4,
                    processing_status = $5,
                    records_count = $6,
                    error_message = $7
                WHERE id = $1
                """,
                event_log.id,
                event_log.event_type.value.value,
                event_log.log_date,
                event_log.file_size,
                event_log.processing_status.value,
                event_log.records_count,
                event_log.error_message
            )
    
    async def delete(self, event_log_id: str) -> bool:
        """Eliminar un event log"""
        async with self._pool.acquire() as conn:
            result = await conn.execute(
                "DELETE FROM event_logs WHERE id = $1",
                event_log_id
            )
            return result.split()[-1] == '1'
    
    def _to_entity(self, row: asyncpg.Record) -> EventLog:
        """Convertir row de DB a entidad de dominio"""
        return EventLog(
            id=row['id'],
            event_type=EventType(EventTypeEnum(row['event_type'])),
            log_date=row['log_date'],
            file_size=row['file_size'],
            processing_status=ProcessingStatus(row['processing_status']),
            records_count=row['records_count'],
            error_message=row['error_message']
        )
```

### 4. Presentation Layer

Controllers que exponen la funcionalidad a través de APIs.

#### FastAPI Controller

```python
# presentation/api/controllers/event_log_controller.py
from fastapi import APIRouter, Depends, HTTPException, Query
from typing import List, Optional
from datetime import datetime

from application.use_cases.commands.collect_event_logs import (
    CollectEventLogsUseCase,
    CollectEventLogsCommand
)
from presentation.api.dependencies import get_collect_use_case
from presentation.api.validators.request_validator import validate_date_range

router = APIRouter(prefix="/api/v1/event-logs", tags=["Event Logs"])

@router.post("/collect")
async def collect_event_logs(
    target_date: datetime = Query(..., description="Target date for collection"),
    event_types: List[str] = Query(default=["API", "RestApi"]),
    force_reprocess: bool = Query(default=False),
    use_case: CollectEventLogsUseCase = Depends(get_collect_use_case)
):
    """
    Endpoint para iniciar la recolección de event logs.
    """
    # Validación de entrada
    validate_date_range(target_date)
    
    # Crear comando
    command = CollectEventLogsCommand(
        target_date=target_date,
        event_types=event_types,
        force_reprocess=force_reprocess
    )
    
    # Ejecutar caso de uso
    result = await use_case.execute(command)
    
    # Manejar resultado
    if not result.success:
        raise HTTPException(
            status_code=500,
            detail={
                "message": "Collection failed",
                "errors": result.errors
            }
        )
    
    return {
        "success": True,
        "processing_run_id": result.processing_run_id,
        "events_collected": result.events_collected,
        "events_skipped": result.events_skipped
    }

@router.get("/")
async def get_event_logs(
    status: Optional[str] = Query(None),
    start_date: Optional[datetime] = Query(None),
    end_date: Optional[datetime] = Query(None),
    limit: int = Query(default=100, le=1000),
    offset: int = Query(default=0, ge=0)
):
    """
    Obtener lista de event logs con filtros opcionales.
    """
    # TODO: Implementar query use case
    pass

@router.get("/{event_log_id}")
async def get_event_log(event_log_id: str):
    """
    Obtener detalles de un event log específico.
    """
    # TODO: Implementar query use case
    pass
```

## 🔧 Dependency Injection

```python
# infrastructure/config/dependency_injection.py
from dependency_injector import containers, providers
import asyncpg
from simple_salesforce import Salesforce

from infrastructure.persistence.postgres.repositories import (
    PostgresEventLogRepository,
    PostgresApiCallRepository
)
from infrastructure.adapters.salesforce import SalesforceAdapter
from application.use_cases.commands import CollectEventLogsUseCase

class Container(containers.DeclarativeContainer):
    """Container principal de dependencias"""
    
    # Configuration
    config = providers.Configuration()
    
    # Database Pool
    db_pool = providers.Resource(
        asyncpg.create_pool,
        host=config.db.host,
        port=config.db.port,
        database=config.db.name,
        user=config.db.user,
        password=config.db.password,
        min_size=10,
        max_size=20
    )
    
    # External Services
    salesforce_client = providers.Singleton(
        Salesforce,
        username=config.salesforce.username,
        password=config.salesforce.password,
        security_token=config.salesforce.token
    )
    
    # Repositories
    event_log_repository = providers.Factory(
        PostgresEventLogRepository,
        db_pool=db_pool
    )
    
    api_call_repository = providers.Factory(
        PostgresApiCallRepository,
        db_pool=db_pool
    )
    
    # Adapters
    salesforce_adapter = providers.Factory(
        SalesforceAdapter,
        client=salesforce_client
    )
    
    # Use Cases
    collect_event_logs_use_case = providers.Factory(
        CollectEventLogsUseCase,
        event_log_repository=event_log_repository,
        salesforce_port=salesforce_adapter,
        logger=providers.Factory(lambda: logging.getLogger(__name__))
    )
```

## 🧪 Testing Strategy

### Unit Tests (Domain Layer)

```python
# tests/unit/domain/entities/test_event_log.py
import pytest
from datetime import datetime
from domain.entities.event_log import EventLog
from domain.value_objects.event_type import EventType, EventTypeEnum
from domain.value_objects.processing_status import ProcessingStatus
from domain.exceptions.domain_exceptions import InvalidStateTransition

class TestEventLog:
    def test_create_valid_event_log(self):
        """Prueba creación de EventLog válido"""
        event_log = EventLog(
            id="test-123",
            event_type=EventType(EventTypeEnum.API),
            log_date=datetime.now(),
            file_size=1000,
            processing_status=ProcessingStatus.PENDING
        )
        assert event_log.id == "test-123"
        assert event_log.can_be_reprocessed() == True
    
    def test_invalid_file_size_raises_error(self):
        """Prueba que file_size negativo lanza error"""
        with pytest.raises(ValueError, match="File size cannot be negative"):
            EventLog(
                id="test-123",
                event_type=EventType(EventTypeEnum.API),
                log_date=datetime.now(),
                file_size=-100,
                processing_status=ProcessingStatus.PENDING
            )
    
    def test_start_processing_from_pending(self):
        """Prueba transición de estado válida"""
        event_log = EventLog(
            id="test-123",
            event_type=EventType(EventTypeEnum.API),
            log_date=datetime.now(),
            file_size=1000,
            processing_status=ProcessingStatus.PENDING
        )
        
        event_log.start_processing()
        assert event_log.processing_status == ProcessingStatus.PROCESSING
    
    def test_cannot_start_processing_from_completed(self):
        """Prueba transición de estado inválida"""
        event_log = EventLog(
            id="test-123",
            event_type=EventType(EventTypeEnum.API),
            log_date=datetime.now(),
            file_size=1000,
            processing_status=ProcessingStatus.COMPLETED
        )
        
        with pytest.raises(InvalidStateTransition):
            event_log.start_processing()
```

### Integration Tests (Repository Layer)

```python
# tests/integration/repositories/test_postgres_event_log_repo.py
import pytest
import asyncio
from datetime import datetime
import asyncpg

from infrastructure.persistence.postgres.repositories import (
    PostgresEventLogRepository
)
from domain.entities.event_log import EventLog
from domain.value_objects.event_type import EventType, EventTypeEnum
from domain.value_objects.processing_status import ProcessingStatus

@pytest.mark.asyncio
class TestPostgresEventLogRepository:
    @pytest.fixture
    async def db_pool(self):
        """Fixture para pool de conexiones de prueba"""
        pool = await asyncpg.create_pool(
            host="localhost",
            port=5432,
            database="test_db",
            user="test_user",
            password="test_pass"
        )
        yield pool
        await pool.close()
    
    @pytest.fixture
    async def repository(self, db_pool):
        """Fixture para repositorio"""
        return PostgresEventLogRepository(db_pool)
    
    async def test_save_and_find_by_id(self, repository):
        """Prueba guardar y recuperar por ID"""
        # Arrange
        event_log = EventLog(
            id="test-123",
            event_type=EventType(EventTypeEnum.API),
            log_date=datetime.now(),
            file_size=1000,
            processing_status=ProcessingStatus.PENDING
        )
        
        # Act
        await repository.save(event_log)
        retrieved = await repository.find_by_id("test-123")
        
        # Assert
        assert retrieved is not None
        assert retrieved.id == event_log.id
        assert retrieved.event_type == event_log.event_type
```

## 🚀 Migration Strategy

### Strangler Fig Pattern

1. **Mantener código legacy funcionando**
2. **Crear nueva estructura en paralelo**
3. **Migrar funcionalidad gradualmente**
4. **Usar feature flags para control**
5. **Eliminar código legacy al final**

```python
# infrastructure/config/feature_flags.py
import os

class FeatureFlags:
    """Control de features durante migración"""
    
    USE_CLEAN_ARCHITECTURE = os.getenv("USE_CLEAN_ARCH", "false") == "true"
    USE_NEW_COLLECTOR = os.getenv("USE_NEW_COLLECTOR", "false") == "true"
    USE_NEW_PROCESSOR = os.getenv("USE_NEW_PROCESSOR", "false") == "true"
    
    @classmethod
    def is_enabled(cls, feature: str) -> bool:
        return getattr(cls, feature, False)

# Uso en el código
if FeatureFlags.is_enabled("USE_CLEAN_ARCHITECTURE"):
    # Usar nueva implementación
    result = await new_use_case.execute(command)
else:
    # Usar implementación legacy
    result = await legacy_service.process()
```

## 📊 Beneficios de Clean Architecture

1. **Independencia de Frameworks**: El dominio no depende de FastAPI, SQLAlchemy, etc.
2. **Testabilidad**: Cada capa se puede probar independientemente
3. **Independencia de UI**: Podemos cambiar de REST a GraphQL sin tocar el dominio
4. **Independencia de Base de Datos**: Podemos cambiar de PostgreSQL a MongoDB
5. **Independencia de Agentes Externos**: Salesforce puede ser reemplazado

## 🎓 Recursos Adicionales

- [Clean Architecture Book](https://www.amazon.com/Clean-Architecture-Craftsmans-Software-Structure/dp/0134494164)
- [DDD Reference](https://www.domainlanguage.com/ddd/reference/)
- [Hexagonal Architecture](https://alistair.cockburn.us/hexagonal-architecture/)
- [SOLID Principles](https://www.digitalocean.com/community/conceptual_articles/s-o-l-i-d-the-first-five-principles-of-object-oriented-design)

---

**Documento creado para el proyecto SalesforceLogs-kubernetes**  
**Versión:** 1.0.0  
**Última actualización:** 2025-01-18