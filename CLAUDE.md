# 🧠 CLAUDE.md - Memoria del Proyecto

## 📋 Contexto del Proyecto

**Nombre:** SalesforceLogs-kubernetes  
**Tipo:** Sistema Enterprise de Recolección de Logs  
**Estado:** Producción (Refactorización en Progreso)  
**Stack:** Python/FastAPI + PostgreSQL + Kubernetes + Prometheus/Grafana

## 🏗️ Arquitectura Actual vs Objetivo

### Estado Actual (Legacy)
- Arquitectura monolítica con responsabilidades mezcladas
- Alto acoplamiento entre componentes
- Dependencias concretas sin abstracciones
- Testing limitado (30% cobertura)

### Arquitectura Objetivo (Clean Architecture)
```
Domain Layer (Core Business Logic)
    ↑
Application Layer (Use Cases)
    ↑
Infrastructure Layer (External Services)
    ↑
Presentation Layer (API/UI)
```

## 🎯 Principios y Buenas Prácticas a Seguir

### SOLID Principles
1. **Single Responsibility**: Una clase, una razón para cambiar
2. **Open/Closed**: Abierto para extensión, cerrado para modificación
3. **Liskov Substitution**: Las subclases deben ser sustituibles
4. **Interface Segregation**: Interfaces específicas mejor que generales
5. **Dependency Inversion**: Depender de abstracciones, no de concretos

### Clean Code Guidelines
- **Nombres descriptivos**: `CollectEventLogsUseCase` no `Process`
- **Funciones pequeñas**: <20 líneas, una sola responsabilidad
- **Sin comentarios obvios**: El código debe ser autodocumentado
- **DRY (Don't Repeat Yourself)**: Evitar duplicación
- **YAGNI (You Aren't Gonna Need It)**: No añadir funcionalidad anticipada

### Domain-Driven Design
- **Ubiquitous Language**: Usar términos del negocio
- **Bounded Contexts**: Separar dominios claramente
- **Aggregates**: Agrupar entidades relacionadas
- **Value Objects**: Objetos inmutables sin identidad
- **Domain Events**: Comunicación entre contextos

## 📁 Estructura de Carpetas Clean Architecture

```
src/
├── domain/                 # Lógica de negocio pura
│   ├── models/            # Entidades y Value Objects
│   ├── repositories/      # Interfaces de repositorios
│   ├── services/          # Servicios de dominio
│   └── exceptions/        # Excepciones de dominio
│
├── application/           # Casos de uso y orquestación
│   ├── use_cases/        # Commands y Queries
│   ├── dtos/             # Data Transfer Objects
│   ├── services/         # Servicios de aplicación
│   └── interfaces/       # Puertos para adapters
│
├── infrastructure/        # Implementaciones concretas
│   ├── adapters/         # Adapters externos (Salesforce, Prometheus)
│   ├── repositories/     # Implementaciones de repositorios
│   ├── persistence/      # Configuración de BD
│   └── config/           # DI Container y configuración
│
└── presentation/          # Capa de presentación
    ├── api/              # FastAPI controllers
    ├── cli/              # Comandos CLI
    ├── schedulers/       # Jobs programados
    └── middleware/       # Cross-cutting concerns
```

## 🔄 Patrones de Diseño Implementados

### Repository Pattern
```python
# Interfaz en Domain
class IEventLogRepository(ABC):
    @abstractmethod
    async def save(self, event_log: EventLog) -> None: pass

# Implementación en Infrastructure
class PostgresEventLogRepository(IEventLogRepository):
    async def save(self, event_log: EventLog) -> None:
        # Implementación específica de PostgreSQL
```

### Use Case Pattern
```python
class CollectEventLogsUseCase:
    def __init__(self, repo: IEventLogRepository):
        self._repo = repo
    
    async def execute(self, command: Command) -> Result:
        # Orquestación sin lógica de negocio
```

### Dependency Injection
```python
container = Container()
container.wire(modules=[__name__])

@inject
async def handler(
    use_case: UseCase = Provide[Container.use_case]
):
    return await use_case.execute()
```

## 🚀 Comandos Importantes

### Desarrollo Local
```bash
# Levantar ambiente local
docker-compose up -d

# Ejecutar tests
pytest tests/ -v --cov=src --cov-report=html

# Verificar calidad de código
python -m pylint src/
python -m black src/ --check
python -m mypy src/

# Ejecutar migrations
alembic upgrade head
```

### Kubernetes Deployment
```bash
# Deploy con kubectl
kubectl apply -f k8s/

# Deploy con Helm
helm install salesforce-logs helm/salesforce-logs/

# Verificar pods
kubectl get pods -n salesforce-logs

# Ver logs
kubectl logs -f deployment/salesforce-collector -n salesforce-logs
```

## 📊 Métricas de Calidad

### Objetivos de Código
- **Cobertura de Tests**: >80%
- **Complejidad Ciclomática**: <10
- **Duplicación de Código**: <5%
- **Deuda Técnica**: <5 días

### Performance Targets
- **Response Time P99**: <500ms
- **Throughput**: >1000 req/seg
- **Error Rate**: <0.1%
- **Availability**: 99.9%

## 🔍 Decisiones Arquitectónicas (ADRs)

### ADR-001: Clean Architecture
**Estado:** Aceptado  
**Decisión:** Adoptar Clean Architecture  
**Razón:** Mejorar mantenibilidad y testabilidad  
**Consecuencias:** Mayor complejidad inicial, mejor escalabilidad

### ADR-002: Async/Await Pattern
**Estado:** Aceptado  
**Decisión:** Usar programación asíncrona  
**Razón:** Mejor performance para I/O  
**Consecuencias:** Complejidad en debugging

### ADR-003: Repository Pattern
**Estado:** Aceptado  
**Decisión:** Abstraer acceso a datos  
**Razón:** Flexibilidad para cambiar BD  
**Consecuencias:** Capa adicional de abstracción

## 🐛 Known Issues y TODOs

### Issues Conocidos
1. Memory leak en procesamiento de archivos grandes
2. Circuit breaker necesita tuning
3. Falta implementar cache para queries frecuentes

### TODOs Prioritarios
- [ ] Implementar CQRS para separar lectura/escritura
- [ ] Añadir OpenTelemetry para tracing distribuido
- [ ] Migrar a OAuth 2.0 para Salesforce
- [ ] Implementar Event Sourcing para auditoría
- [ ] Añadir rate limiting granular

## 📚 Referencias y Recursos

### Libros Esenciales
- Clean Architecture - Robert C. Martin
- Domain-Driven Design - Eric Evans
- Implementing DDD - Vaughn Vernon
- Patterns of Enterprise Application Architecture - Martin Fowler

### Documentación Técnica
- [FastAPI Best Practices](https://fastapi.tiangolo.com/tutorial/best-practices/)
- [PostgreSQL Performance](https://www.postgresql.org/docs/current/performance-tips.html)
- [Kubernetes Patterns](https://kubernetes.io/docs/concepts/cluster-administration/manage-deployment/)
- [Python Async/Await](https://docs.python.org/3/library/asyncio.html)

### Herramientas de Desarrollo
- **IDE:** VSCode con extensiones Python
- **Linting:** pylint, flake8, black
- **Testing:** pytest, pytest-asyncio, pytest-cov
- **Monitoring:** Prometheus, Grafana, Jaeger
- **CI/CD:** GitHub Actions, ArgoCD

## 🔐 Seguridad

### Principios de Seguridad
1. **Defense in Depth**: Múltiples capas de seguridad
2. **Least Privilege**: Mínimos permisos necesarios
3. **Zero Trust**: Verificar siempre, nunca confiar
4. **Encryption**: Datos cifrados en tránsito y reposo

### Checklist de Seguridad
- [ ] Validación de entrada en todos los endpoints
- [ ] Sanitización contra SQL injection
- [ ] Rate limiting implementado
- [ ] Secrets en Kubernetes Secrets/Vault
- [ ] TLS/SSL para todas las comunicaciones
- [ ] Auditoría y logging de accesos
- [ ] RBAC configurado correctamente

## 🎯 Tips para Desarrollo

### Al añadir nueva funcionalidad
1. Empezar por el dominio (modelos y reglas)
2. Crear el use case correspondiente
3. Implementar el repository si es necesario
4. Añadir el controller/endpoint
5. Escribir tests en cada capa
6. Actualizar documentación

### Al refactorizar
1. Escribir tests para código existente
2. Refactorizar manteniendo tests verdes
3. Aplicar principios SOLID
4. Revisar con el equipo
5. Actualizar documentación

### Code Review Checklist
- [ ] ¿Sigue principios SOLID?
- [ ] ¿Tiene tests adecuados?
- [ ] ¿Es fácil de entender?
- [ ] ¿Maneja errores correctamente?
- [ ] ¿Está documentado?
- [ ] ¿Performance es aceptable?
- [ ] ¿Es seguro?

## 📈 Métricas del Proyecto

### Estado Actual
- **Líneas de Código**: ~5,000
- **Archivos**: 50+
- **Test Coverage**: 30%
- **Complejidad Promedio**: 15

### Post-Refactoring (Objetivo)
- **Líneas de Código**: ~4,000 (más limpio)
- **Archivos**: 80+ (mejor organizado)
- **Test Coverage**: 80%+
- **Complejidad Promedio**: <10

---

**Última Actualización:** 2025-01-18  
**Mantenido por:** Equipo de Arquitectura  
**Versión:** 2.0.0 (Clean Architecture)

## 🤝 Contacto y Soporte

- **Arquitecto Principal:** python-batch-clean-architect
- **DevOps Lead:** kubernetes-devops-expert
- **QA Lead:** general-purpose
- **Slack Channel:** #salesforce-logs-refactor
- **Confluence:** [Documentación Técnica](wiki-link)