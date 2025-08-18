# 🔄 Plan de Refactorización - Clean Architecture

## 📋 Resumen Ejecutivo

Este documento detalla el plan completo de refactorización del sistema SalesforceLogs hacia una arquitectura limpia (Clean Architecture), siguiendo los principios SOLID y las mejores prácticas de desarrollo de software.

**Duración Estimada:** 6-8 semanas  
**Equipo Requerido:** 2-3 desarrolladores senior  
**Riesgo:** Medio (sistema en producción)  
**ROI Esperado:** Reducción del 60% en tiempo de mantenimiento

## 🎯 Objetivos

1. **Separación de Responsabilidades**: Aplicar SRP en todos los componentes
2. **Inversión de Dependencias**: El dominio no depende de infraestructura
3. **Testabilidad**: Alcanzar 80%+ de cobertura de código
4. **Mantenibilidad**: Reducir complejidad ciclomática
5. **Escalabilidad**: Preparar para microservicios futuros

## 📊 Asignación de Tareas por Agente

### 🤖 python-batch-clean-architect
**Responsabilidades:** Domain Layer y Application Layer
- Diseñar modelos de dominio puros
- Implementar value objects y entities
- Crear use cases siguiendo Command/Query pattern
- Definir interfaces y contratos

### 🤖 kubernetes-devops-expert
**Responsabilidades:** Infrastructure y Deployment
- Refactorizar configuración de Kubernetes
- Implementar GitOps con ArgoCD
- Optimizar Dockerfiles para multi-stage builds
- Configurar CI/CD pipelines

### 🤖 general-purpose
**Responsabilidades:** Testing y Documentation
- Crear suite de tests completa
- Actualizar documentación técnica
- Generar diagramas de arquitectura
- Validar código contra principios SOLID

## 📅 Cronograma Detallado

### FASE 1: Domain Layer (Semana 1-2)
**Asignado a:** python-batch-clean-architect

#### Semana 1
- [ ] **Día 1-2**: Crear estructura de carpetas para Clean Architecture
  ```
  src/
  ├── domain/
  │   ├── models/
  │   ├── repositories/
  │   ├── services/
  │   └── exceptions/
  ```

- [ ] **Día 3-4**: Implementar modelos de dominio
  - `EventLog` entity con reglas de negocio
  - `ApiCall` entity con validaciones
  - `ProcessingRun` aggregate root
  - Value Objects: `EventType`, `LogDate`, `RequestId`

- [ ] **Día 5**: Definir interfaces de repositorios
  ```python
  # domain/repositories/ievent_log_repository.py
  from abc import ABC, abstractmethod
  
  class IEventLogRepository(ABC):
      @abstractmethod
      async def save(self, event_log: EventLog) -> None: pass
      
      @abstractmethod
      async def find_by_id(self, id: str) -> Optional[EventLog]: pass
  ```

#### Semana 2
- [ ] **Día 1-2**: Implementar servicios de dominio
  - `LogProcessor`: Lógica de procesamiento
  - `MetricsCalculator`: Cálculo de métricas
  - `Validator`: Reglas de validación

- [ ] **Día 3-4**: Crear excepciones de dominio
  ```python
  class DomainException(Exception): pass
  class InvalidEventLogException(DomainException): pass
  class ProcessingException(DomainException): pass
  ```

- [ ] **Día 5**: Code review y ajustes

### FASE 2: Application Layer (Semana 3-4)
**Asignado a:** python-batch-clean-architect

#### Semana 3
- [ ] **Día 1-2**: Implementar Use Cases principales
  ```python
  # application/use_cases/collect_event_logs.py
  class CollectEventLogsUseCase:
      def __init__(self, repo: IEventLogRepository, adapter: ISalesforceAdapter):
          self._repo = repo
          self._adapter = adapter
      
      async def execute(self, command: CollectCommand) -> Result:
          # Orquestación sin lógica de negocio
          pass
  ```

- [ ] **Día 3-4**: Crear DTOs y mappers
  - `EventLogDTO` para transferencia de datos
  - `ApiCallDTO` para respuestas
  - Mappers dominio <-> DTO

- [ ] **Día 5**: Implementar servicios de aplicación

#### Semana 4
- [ ] **Día 1-2**: Command/Query handlers
- [ ] **Día 3-4**: Event bus para comunicación
- [ ] **Día 5**: Integration tests

### FASE 3: Infrastructure Layer (Semana 5-6)
**Asignado a:** kubernetes-devops-expert

#### Semana 5
- [ ] **Día 1-2**: Implementar repositorios concretos
  ```python
  # infrastructure/repositories/postgres_event_log_repository.py
  class PostgresEventLogRepository(IEventLogRepository):
      def __init__(self, db_pool: asyncpg.Pool):
          self._pool = db_pool
      
      async def save(self, event_log: EventLog) -> None:
          # Implementación específica de PostgreSQL
          pass
  ```

- [ ] **Día 3-4**: Crear adapters externos
  - `SalesforceApiAdapter`
  - `PrometheusMetricsAdapter`
  - `FileSystemAdapter`

- [ ] **Día 5**: Circuit Breaker y retry logic

#### Semana 6
- [ ] **Día 1-2**: Dependency Injection Container
  ```python
  # infrastructure/config/container.py
  from dependency_injector import containers, providers
  
  class Container(containers.DeclarativeContainer):
      config = providers.Configuration()
      db_pool = providers.Resource(create_pool)
      event_log_repo = providers.Factory(PostgresEventLogRepository)
  ```

- [ ] **Día 3-4**: Configuración y secrets management
- [ ] **Día 5**: Docker y Kubernetes updates

### FASE 4: Presentation Layer (Semana 7)
**Asignado a:** general-purpose

- [ ] **Día 1-2**: Refactorizar FastAPI controllers
- [ ] **Día 3**: Separar scheduler
- [ ] **Día 4**: Middleware y error handling
- [ ] **Día 5**: API documentation (OpenAPI)

### FASE 5: Testing & Quality (Semana 8)
**Asignado a:** general-purpose

- [ ] **Día 1-2**: Unit tests (domain layer)
- [ ] **Día 3**: Integration tests (repositories)
- [ ] **Día 4**: End-to-end tests
- [ ] **Día 5**: Performance tests

### FASE 6: Cleanup & Documentation (Semana 8)
**Asignado a:** general-purpose

- [ ] **Día 1**: Eliminar código duplicado
- [ ] **Día 2**: Actualizar documentación
- [ ] **Día 3**: Crear guías de desarrollo
- [ ] **Día 4**: Training para el equipo
- [ ] **Día 5**: Deployment a producción

## 🏗️ Arquitectura Objetivo

```mermaid
graph TB
    subgraph "Clean Architecture Layers"
        subgraph "Domain (Core)"
            D1[Entities]
            D2[Value Objects]
            D3[Domain Services]
            D4[Repository Interfaces]
        end
        
        subgraph "Application"
            A1[Use Cases]
            A2[DTOs]
            A3[Application Services]
        end
        
        subgraph "Infrastructure"
            I1[Database]
            I2[External APIs]
            I3[Message Queue]
        end
        
        subgraph "Presentation"
            P1[REST API]
            P2[GraphQL]
            P3[CLI]
        end
    end
    
    P1 --> A1
    P2 --> A1
    P3 --> A1
    A1 --> D3
    D3 --> D4
    I1 -.-> D4
    I2 -.-> A3
```

## 📏 Métricas de Éxito

| Métrica | Actual | Objetivo |
|---------|--------|----------|
| Cobertura de Tests | 30% | 80%+ |
| Complejidad Ciclomática | 15 | <10 |
| Acoplamiento | Alto | Bajo |
| Cohesión | Baja | Alta |
| Tiempo de Build | 5 min | <2 min |
| Tiempo de Deploy | 10 min | <5 min |
| MTTR (Mean Time To Repair) | 2 horas | <30 min |

## 🚨 Gestión de Riesgos

### Riesgos Identificados

1. **Interrupción del servicio**
   - Mitigación: Feature flags y deploy gradual
   - Responsable: kubernetes-devops-expert

2. **Pérdida de funcionalidad**
   - Mitigación: Tests exhaustivos antes de cada fase
   - Responsable: general-purpose

3. **Resistencia del equipo**
   - Mitigación: Training y documentación clara
   - Responsable: python-batch-clean-architect

## 🔄 Estrategia de Migración

### Approach: Strangler Fig Pattern

1. **Crear nueva estructura** paralela a la existente
2. **Migrar funcionalidad** gradualmente
3. **Redirigir tráfico** usando feature flags
4. **Eliminar código legacy** una vez validado

### Ejemplo de Feature Flag

```python
# infrastructure/config/feature_flags.py
class FeatureFlags:
    USE_CLEAN_ARCHITECTURE = os.getenv("USE_CLEAN_ARCH", "false") == "true"
    
    @classmethod
    def is_enabled(cls, feature: str) -> bool:
        return getattr(cls, feature, False)

# En el código
if FeatureFlags.is_enabled("USE_CLEAN_ARCHITECTURE"):
    # Usar nuevo código
    result = await use_case.execute(command)
else:
    # Usar código legacy
    result = await old_service.process()
```

## 📚 Recursos y Referencias

- [Clean Architecture - Robert C. Martin](https://blog.cleancoder.com/uncle-bob/2012/08/13/the-clean-architecture.html)
- [Domain-Driven Design - Eric Evans](https://www.domainlanguage.com/ddd/)
- [Implementing Domain-Driven Design - Vaughn Vernon](https://www.amazon.com/Implementing-Domain-Driven-Design-Vaughn-Vernon/dp/0321834577)
- [Patterns of Enterprise Application Architecture - Martin Fowler](https://martinfowler.com/eaa/)

## ✅ Checklist Pre-Refactoring

- [ ] Backup completo de la base de datos
- [ ] Tests de regresión ejecutados
- [ ] Documentación actual respaldada
- [ ] Ambiente de staging preparado
- [ ] Rollback plan definido
- [ ] Equipo informado y capacitado
- [ ] Métricas baseline capturadas

## 📝 Notas de Implementación

### Convenciones de Código

```python
# ✅ BUENO - Dependency Injection
class UseCase:
    def __init__(self, repository: IRepository):
        self._repository = repository

# ❌ MALO - Dependencia Directa
class UseCase:
    def __init__(self):
        self._repository = PostgresRepository()
```

### Testing Strategy

```python
# Unit Test - Domain Layer
def test_event_log_can_be_processed():
    event_log = EventLog(status=ProcessingStatus.PENDING)
    assert event_log.can_be_processed() == True

# Integration Test - Repository
async def test_repository_saves_event_log():
    repo = PostgresEventLogRepository(test_db_pool)
    event_log = EventLog(id="test-123")
    await repo.save(event_log)
    
    retrieved = await repo.find_by_id("test-123")
    assert retrieved == event_log
```

## 🎯 Conclusión

Este plan de refactorización transformará el sistema actual en una arquitectura limpia, mantenible y escalable. La inversión de tiempo se recuperará rápidamente mediante:

- **Reducción de bugs**: Código más predecible
- **Faster time-to-market**: Nuevas features más rápidas
- **Mejor developer experience**: Código más fácil de entender
- **Escalabilidad**: Preparado para crecimiento futuro

---

**Última actualización:** $(date)
**Próxima revisión:** Semanal durante la implementación
**Contacto:** Arquitectura Team