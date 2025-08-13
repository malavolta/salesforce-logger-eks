# Salesforce Logs Collection System - Project Structure

## Complete Directory Layout

```
salesforce-logs-kubernetes/
├── README.md
├── PROJECT_PLAN.md
├── ARCHITECTURE.md
├── SECURITY.md
├── DEPLOYMENT_GUIDE.md
├── .gitignore
├── .env.example
├── Makefile
├── docker-compose.yml                    # Local development
│
├── apps/                                 # Application source code
│   ├── collector/                        # Python log collector
│   │   ├── src/
│   │   │   ├── __init__.py
│   │   │   ├── main.py
│   │   │   ├── collector.py
│   │   │   ├── salesforce_client.py
│   │   │   ├── database.py
│   │   │   ├── metrics.py
│   │   │   └── config.py
│   │   ├── requirements.txt
│   │   ├── Dockerfile
│   │   ├── tests/
│   │   │   ├── __init__.py
│   │   │   ├── test_collector.py
│   │   │   ├── test_salesforce_client.py
│   │   │   └── fixtures/
│   │   └── scripts/
│   │       ├── health-check.py
│   │       └── migrate.py
│   │
│   └── monitoring/                       # Custom monitoring components
│       ├── alerts/
│       ├── dashboards/
│       └── exporters/
│
├── helm/                                 # Helm charts
│   ├── salesforce-logs/                  # Main umbrella chart
│   │   ├── Chart.yaml
│   │   ├── values.yaml
│   │   ├── values-dev.yaml
│   │   ├── values-staging.yaml
│   │   ├── values-prod.yaml
│   │   ├── templates/
│   │   │   ├── namespace.yaml
│   │   │   ├── collector/
│   │   │   │   ├── deployment.yaml
│   │   │   │   ├── cronjob.yaml
│   │   │   │   ├── service.yaml
│   │   │   │   ├── configmap.yaml
│   │   │   │   └── secret.yaml
│   │   │   ├── postgresql/
│   │   │   │   ├── deployment.yaml
│   │   │   │   ├── service.yaml
│   │   │   │   ├── pvc.yaml
│   │   │   │   ├── configmap.yaml
│   │   │   │   └── secret.yaml
│   │   │   ├── grafana/
│   │   │   │   ├── deployment.yaml
│   │   │   │   ├── service.yaml
│   │   │   │   ├── ingress.yaml
│   │   │   │   ├── configmap.yaml
│   │   │   │   └── secret.yaml
│   │   │   ├── monitoring/
│   │   │   │   ├── servicemonitor.yaml
│   │   │   │   ├── prometheusrule.yaml
│   │   │   │   └── alertmanager.yaml
│   │   │   ├── security/
│   │   │   │   ├── rbac.yaml
│   │   │   │   ├── networkpolicy.yaml
│   │   │   │   ├── podsecuritypolicy.yaml
│   │   │   │   └── securitycontext.yaml
│   │   │   └── _helpers.tpl
│   │   └── charts/                       # Dependency charts
│   │
│   └── infrastructure/                   # Infrastructure charts
│       ├── prometheus-stack/
│       ├── cert-manager/
│       └── ingress-nginx/
│
├── kubernetes/                           # Raw Kubernetes manifests
│   ├── namespace/
│   │   └── salesforce-logs.yaml
│   ├── development/
│   ├── staging/
│   └── production/
│
├── scripts/                              # Deployment and utility scripts
│   ├── install.sh
│   ├── upgrade.sh
│   ├── backup.sh
│   ├── restore.sh
│   ├── health-check.sh
│   ├── cleanup.sh
│   └── setup/
│       ├── cluster-setup.sh
│       ├── prerequisites.sh
│       └── ssl-setup.sh
│
├── config/                               # Configuration files
│   ├── development/
│   │   ├── collector.yaml
│   │   ├── database.yaml
│   │   └── monitoring.yaml
│   ├── staging/
│   └── production/
│
├── monitoring/                           # Monitoring configurations
│   ├── grafana/
│   │   ├── dashboards/
│   │   │   ├── salesforce-overview.json
│   │   │   ├── collector-metrics.json
│   │   │   ├── database-performance.json
│   │   │   └── infrastructure.json
│   │   ├── datasources/
│   │   │   ├── prometheus.yaml
│   │   │   └── postgresql.yaml
│   │   └── provisioning/
│   ├── prometheus/
│   │   ├── rules/
│   │   │   ├── salesforce-alerts.yaml
│   │   │   ├── collector-alerts.yaml
│   │   │   └── infrastructure-alerts.yaml
│   │   └── targets/
│   └── alertmanager/
│       ├── config.yaml
│       └── templates/
│
├── database/                             # Database schemas and migrations
│   ├── migrations/
│   │   ├── 001_initial_schema.sql
│   │   ├── 002_add_indexes.sql
│   │   └── 003_add_partitioning.sql
│   ├── schemas/
│   │   ├── event_logs.sql
│   │   ├── metrics.sql
│   │   └── audit.sql
│   └── seeds/
│       └── test_data.sql
│
├── security/                             # Security configurations
│   ├── rbac/
│   │   ├── collector-rbac.yaml
│   │   ├── monitoring-rbac.yaml
│   │   └── admin-rbac.yaml
│   ├── network-policies/
│   │   ├── collector-network-policy.yaml
│   │   ├── database-network-policy.yaml
│   │   └── monitoring-network-policy.yaml
│   ├── pod-security-policies/
│   └── certificates/
│       ├── ca/
│       ├── tls/
│       └── secrets/
│
├── ci-cd/                                # CI/CD pipeline configurations
│   ├── github-actions/
│   │   ├── .github/
│   │   │   └── workflows/
│   │   │       ├── ci.yml
│   │   │       ├── cd-dev.yml
│   │   │       ├── cd-staging.yml
│   │   │       ├── cd-prod.yml
│   │   │       ├── security-scan.yml
│   │   │       └── dependency-check.yml
│   ├── gitlab-ci/
│   │   └── .gitlab-ci.yml
│   ├── jenkins/
│   │   ├── Jenkinsfile
│   │   └── pipeline/
│   └── tekton/
│       ├── tasks/
│       ├── pipelines/
│       └── triggers/
│
├── docs/                                 # Documentation
│   ├── architecture/
│   │   ├── overview.md
│   │   ├── components.md
│   │   ├── data-flow.md
│   │   └── security.md
│   ├── deployment/
│   │   ├── prerequisites.md
│   │   ├── installation.md
│   │   ├── configuration.md
│   │   └── troubleshooting.md
│   ├── development/
│   │   ├── setup.md
│   │   ├── testing.md
│   │   ├── contributing.md
│   │   └── style-guide.md
│   ├── operations/
│   │   ├── monitoring.md
│   │   ├── backup-restore.md
│   │   ├── scaling.md
│   │   └── disaster-recovery.md
│   └── api/
│       ├── collector-api.md
│       └── metrics-api.md
│
├── tests/                                # Integration and E2E tests
│   ├── integration/
│   │   ├── test_salesforce_integration.py
│   │   ├── test_database_integration.py
│   │   └── test_monitoring_integration.py
│   ├── e2e/
│   │   ├── test_full_pipeline.py
│   │   └── test_backup_restore.py
│   ├── load/
│   │   ├── test_collector_performance.py
│   │   └── test_database_performance.py
│   ├── security/
│   │   ├── test_rbac.py
│   │   ├── test_network_policies.py
│   │   └── test_encryption.py
│   └── fixtures/
│       ├── salesforce_data/
│       └── test_configs/
│
├── backup/                               # Backup and disaster recovery
│   ├── scripts/
│   │   ├── backup-database.sh
│   │   ├── backup-configs.sh
│   │   └── restore.sh
│   ├── policies/
│   │   ├── retention-policy.yaml
│   │   └── backup-schedule.yaml
│   └── templates/
│       ├── backup-job.yaml
│       └── restore-job.yaml
│
├── tools/                                # Development and operational tools
│   ├── dev-setup/
│   │   ├── setup-local-env.sh
│   │   ├── install-dependencies.sh
│   │   └── configure-pre-commit.sh
│   ├── migration/
│   │   ├── migrate-from-v1.sh
│   │   └── data-migration.py
│   └── utilities/
│       ├── log-parser.py
│       ├── config-validator.py
│       └── health-checker.py
│
└── examples/                             # Usage examples
    ├── basic-setup/
    ├── custom-configurations/
    ├── multi-environment/
    └── integration-examples/
```

## Key Design Principles

### 1. Separation of Concerns
- **apps/**: Application code with clear separation between collector, monitoring, and utilities
- **helm/**: Kubernetes deployment configurations
- **config/**: Environment-specific configurations
- **monitoring/**: Observability stack
- **security/**: Security policies and configurations

### 2. Environment Management
- Separate values files for dev/staging/prod
- Environment-specific configurations
- Secret management per environment

### 3. Production Readiness
- Comprehensive monitoring and alerting
- Backup and disaster recovery
- Security best practices
- CI/CD automation
- Testing at all levels

### 4. Operational Excellence
- Clear documentation structure
- Automated deployment scripts
- Health checks and diagnostics
- Performance testing
- Security scanning

### 5. Maintainability
- Modular Helm chart structure
- Comprehensive testing
- Code quality tools
- Migration scripts
- Development tooling

This structure follows cloud-native and DevOps best practices, ensuring the system is:
- **Scalable**: Easy to add new components
- **Maintainable**: Clear separation and documentation
- **Secure**: Security-first approach
- **Observable**: Comprehensive monitoring
- **Reliable**: Backup and disaster recovery
- **Testable**: Testing at all levels