# Salesforce Logs Collection System - Architecture Design

## System Architecture Overview

```mermaid
graph TB
    subgraph "Salesforce Org"
        SF_API[Salesforce EventLogFile API]
        SF_STREAM[Streaming API]
    end
    
    subgraph "Kubernetes Cluster"
        subgraph "salesforce-logs namespace"
            subgraph "Data Collection Layer"
                COLLECTOR[Log Collector Service]
                CRONJOB[Scheduled Collection Jobs]
                METRICS[Metrics Exporter]
            end
            
            subgraph "Data Storage Layer"
                POSTGRES[(PostgreSQL Primary)]
                PG_REPLICA[(PostgreSQL Replica)]
                PVC_DB[Persistent Volume Claims]
            end
            
            subgraph "Monitoring & Observability"
                GRAFANA[Grafana]
                PROMETHEUS[Prometheus]
                ALERTMANAGER[AlertManager]
            end
            
            subgraph "Security Layer"
                RBAC[RBAC Policies]
                NET_POL[Network Policies]
                SECRETS[Secrets Management]
            end
        end
        
        subgraph "Infrastructure Services"
            INGRESS[Ingress Controller]
            CERT_MGR[Cert Manager]
            DNS[External DNS]
        end
    end
    
    subgraph "External Services"
        BACKUP_STORAGE[(Backup Storage)]
        LOG_SHIPPING[Log Shipping]
        ALERTING[External Alerting]
    end
    
    SF_API --> COLLECTOR
    SF_STREAM --> COLLECTOR
    COLLECTOR --> POSTGRES
    POSTGRES --> PG_REPLICA
    COLLECTOR --> METRICS
    METRICS --> PROMETHEUS
    PROMETHEUS --> GRAFANA
    PROMETHEUS --> ALERTMANAGER
    POSTGRES --> BACKUP_STORAGE
    ALERTMANAGER --> ALERTING
    GRAFANA --> INGRESS
```

## Component Architecture

### 1. Data Collection Layer

#### 1.1 Log Collector Service
```yaml
# Production-ready collector deployment
apiVersion: apps/v1
kind: Deployment
metadata:
  name: salesforce-collector
  namespace: salesforce-logs
spec:
  replicas: 3
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 1
      maxUnavailable: 1
  selector:
    matchLabels:
      app: salesforce-collector
  template:
    metadata:
      labels:
        app: salesforce-collector
        version: v1.0.0
      annotations:
        prometheus.io/scrape: "true"
        prometheus.io/port: "8080"
        prometheus.io/path: "/metrics"
    spec:
      serviceAccountName: salesforce-collector
      securityContext:
        runAsNonRoot: true
        runAsUser: 1001
        fsGroup: 2000
      containers:
      - name: collector
        image: salesforce-collector:v1.0.0
        imagePullPolicy: Always
        ports:
        - containerPort: 8080
          name: metrics
          protocol: TCP
        - containerPort: 8090
          name: health
          protocol: TCP
        env:
        - name: LOG_LEVEL
          value: "INFO"
        - name: METRICS_PORT
          value: "8080"
        - name: HEALTH_PORT
          value: "8090"
        envFrom:
        - secretRef:
            name: salesforce-credentials
        - configMapRef:
            name: collector-config
        resources:
          requests:
            memory: "256Mi"
            cpu: "100m"
          limits:
            memory: "1Gi"
            cpu: "500m"
        livenessProbe:
          httpGet:
            path: /health
            port: health
          initialDelaySeconds: 30
          periodSeconds: 10
          timeoutSeconds: 5
          failureThreshold: 3
        readinessProbe:
          httpGet:
            path: /ready
            port: health
          initialDelaySeconds: 10
          periodSeconds: 5
          timeoutSeconds: 3
          failureThreshold: 2
        volumeMounts:
        - name: tmp
          mountPath: /tmp
        - name: cache
          mountPath: /app/cache
      volumes:
      - name: tmp
        emptyDir: {}
      - name: cache
        emptyDir:
          sizeLimit: 1Gi
```

#### 1.2 Scheduled Collection Jobs
```yaml
apiVersion: batch/v1
kind: CronJob
metadata:
  name: salesforce-batch-collector
  namespace: salesforce-logs
spec:
  schedule: "0 */4 * * *"  # Every 4 hours
  timeZone: "UTC"
  concurrencyPolicy: Forbid
  successfulJobsHistoryLimit: 3
  failedJobsHistoryLimit: 1
  jobTemplate:
    spec:
      backoffLimit: 3
      activeDeadlineSeconds: 3600  # 1 hour timeout
      template:
        spec:
          serviceAccountName: salesforce-collector
          restartPolicy: OnFailure
          securityContext:
            runAsNonRoot: true
            runAsUser: 1001
            fsGroup: 2000
          containers:
          - name: batch-collector
            image: salesforce-collector:v1.0.0
            command: ["python", "-m", "collector.batch_runner"]
            env:
            - name: JOB_TYPE
              value: "BATCH_COLLECTION"
            - name: BATCH_SIZE
              value: "1000"
            envFrom:
            - secretRef:
                name: salesforce-credentials
            - configMapRef:
                name: collector-config
            resources:
              requests:
                memory: "512Mi"
                cpu: "200m"
              limits:
                memory: "2Gi"
                cpu: "1000m"
```

### 2. Data Storage Layer

#### 2.1 PostgreSQL Primary
```yaml
apiVersion: apps/v1
kind: StatefulSet
metadata:
  name: postgresql-primary
  namespace: salesforce-logs
spec:
  replicas: 1
  serviceName: postgresql-primary
  selector:
    matchLabels:
      app: postgresql
      role: primary
  template:
    metadata:
      labels:
        app: postgresql
        role: primary
    spec:
      securityContext:
        fsGroup: 999
      containers:
      - name: postgresql
        image: postgres:15-alpine
        env:
        - name: POSTGRES_DB
          value: salesforce_logs
        - name: POSTGRES_USER
          valueFrom:
            secretKeyRef:
              name: postgresql-credentials
              key: username
        - name: POSTGRES_PASSWORD
          valueFrom:
            secretKeyRef:
              name: postgresql-credentials
              key: password
        - name: POSTGRES_REPLICATION_USER
          valueFrom:
            secretKeyRef:
              name: postgresql-credentials
              key: replication_username
        - name: POSTGRES_REPLICATION_PASSWORD
          valueFrom:
            secretKeyRef:
              name: postgresql-credentials
              key: replication_password
        ports:
        - containerPort: 5432
          name: postgresql
        volumeMounts:
        - name: postgresql-data
          mountPath: /var/lib/postgresql/data
        - name: postgresql-config
          mountPath: /etc/postgresql/postgresql.conf
          subPath: postgresql.conf
        - name: postgresql-hba
          mountPath: /etc/postgresql/pg_hba.conf
          subPath: pg_hba.conf
        resources:
          requests:
            memory: "1Gi"
            cpu: "500m"
          limits:
            memory: "4Gi"
            cpu: "2000m"
        livenessProbe:
          exec:
            command:
            - /bin/bash
            - -c
            - pg_isready -U $POSTGRES_USER -d $POSTGRES_DB
          initialDelaySeconds: 30
          periodSeconds: 10
        readinessProbe:
          exec:
            command:
            - /bin/bash
            - -c
            - pg_isready -U $POSTGRES_USER -d $POSTGRES_DB
          initialDelaySeconds: 5
          periodSeconds: 5
      volumes:
      - name: postgresql-config
        configMap:
          name: postgresql-config
      - name: postgresql-hba
        configMap:
          name: postgresql-hba
  volumeClaimTemplates:
  - metadata:
      name: postgresql-data
    spec:
      accessModes: ["ReadWriteOnce"]
      storageClassName: fast-ssd
      resources:
        requests:
          storage: 100Gi
```

#### 2.2 PostgreSQL Configuration
```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: postgresql-config
  namespace: salesforce-logs
data:
  postgresql.conf: |
    # Connection Settings
    listen_addresses = '*'
    port = 5432
    max_connections = 200
    
    # Memory Settings
    shared_buffers = '1GB'
    effective_cache_size = '3GB'
    work_mem = '16MB'
    maintenance_work_mem = '256MB'
    
    # WAL Settings
    wal_level = replica
    max_wal_senders = 3
    wal_keep_size = '1GB'
    hot_standby = on
    
    # Checkpoints
    checkpoint_completion_target = 0.9
    checkpoint_timeout = '15min'
    max_wal_size = '2GB'
    min_wal_size = '1GB'
    
    # Logging
    log_destination = 'stderr'
    logging_collector = on
    log_directory = '/var/log/postgresql'
    log_filename = 'postgresql-%Y-%m-%d.log'
    log_statement = 'mod'
    log_min_duration_statement = 1000
    
    # Performance
    random_page_cost = 1.1
    effective_io_concurrency = 200
    
    # Archiving
    archive_mode = on
    archive_command = 'pgbackrest --stanza=main archive-push %p'
```

### 3. Monitoring & Observability Layer

#### 3.1 Prometheus Configuration
```yaml
apiVersion: monitoring.coreos.com/v1
kind: Prometheus
metadata:
  name: salesforce-logs-prometheus
  namespace: salesforce-logs
spec:
  replicas: 2
  retention: "30d"
  storage:
    volumeClaimTemplate:
      spec:
        storageClassName: fast-ssd
        resources:
          requests:
            storage: 50Gi
  serviceAccountName: prometheus
  serviceMonitorSelector:
    matchLabels:
      team: salesforce-logs
  ruleSelector:
    matchLabels:
      team: salesforce-logs
  resources:
    requests:
      memory: "2Gi"
      cpu: "500m"
    limits:
      memory: "8Gi"
      cpu: "2000m"
  securityContext:
    runAsNonRoot: true
    runAsUser: 1001
    fsGroup: 2000
```

#### 3.2 Grafana Deployment
```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: grafana
  namespace: salesforce-logs
spec:
  replicas: 2
  selector:
    matchLabels:
      app: grafana
  template:
    metadata:
      labels:
        app: grafana
    spec:
      serviceAccountName: grafana
      securityContext:
        runAsNonRoot: true
        runAsUser: 472
        fsGroup: 472
      containers:
      - name: grafana
        image: grafana/grafana:10.2.0
        ports:
        - containerPort: 3000
          name: http
        env:
        - name: GF_SECURITY_ADMIN_PASSWORD
          valueFrom:
            secretKeyRef:
              name: grafana-credentials
              key: admin-password
        - name: GF_DATABASE_TYPE
          value: postgres
        - name: GF_DATABASE_HOST
          value: postgresql-primary:5432
        - name: GF_DATABASE_NAME
          value: grafana
        - name: GF_DATABASE_USER
          valueFrom:
            secretKeyRef:
              name: grafana-db-credentials
              key: username
        - name: GF_DATABASE_PASSWORD
          valueFrom:
            secretKeyRef:
              name: grafana-db-credentials
              key: password
        volumeMounts:
        - name: grafana-storage
          mountPath: /var/lib/grafana
        - name: dashboards-provisioning
          mountPath: /etc/grafana/provisioning/dashboards
        - name: datasources-provisioning
          mountPath: /etc/grafana/provisioning/datasources
        resources:
          requests:
            memory: "256Mi"
            cpu: "100m"
          limits:
            memory: "1Gi"
            cpu: "500m"
        livenessProbe:
          httpGet:
            path: /api/health
            port: http
          initialDelaySeconds: 60
          periodSeconds: 30
        readinessProbe:
          httpGet:
            path: /api/health
            port: http
          initialDelaySeconds: 10
          periodSeconds: 10
      volumes:
      - name: grafana-storage
        persistentVolumeClaim:
          claimName: grafana-storage
      - name: dashboards-provisioning
        configMap:
          name: grafana-dashboards
      - name: datasources-provisioning
        configMap:
          name: grafana-datasources
```

## Helm Chart Structure

### Main Chart Values
```yaml
# helm/salesforce-logs/values.yaml
global:
  namespace: salesforce-logs
  imageRegistry: docker.io
  storageClass: fast-ssd
  monitoring:
    enabled: true
  security:
    podSecurityPolicy: true
    networkPolicies: true

collector:
  image:
    repository: salesforce-collector
    tag: v1.0.0
    pullPolicy: Always
  replicas: 3
  resources:
    requests:
      memory: 256Mi
      cpu: 100m
    limits:
      memory: 1Gi
      cpu: 500m
  autoscaling:
    enabled: true
    minReplicas: 2
    maxReplicas: 10
    targetCPUUtilizationPercentage: 70
    targetMemoryUtilizationPercentage: 80
  
  schedule:
    batch: "0 */4 * * *"
    maintenance: "0 2 * * 0"
  
  config:
    logLevel: INFO
    batchSize: 1000
    retryAttempts: 3
    apiTimeout: 30

postgresql:
  enabled: true
  primary:
    replicas: 1
    resources:
      requests:
        memory: 1Gi
        cpu: 500m
      limits:
        memory: 4Gi
        cpu: 2000m
    persistence:
      enabled: true
      size: 100Gi
      storageClass: fast-ssd
  
  readReplicas:
    enabled: true
    replicas: 1
    resources:
      requests:
        memory: 512Mi
        cpu: 250m
      limits:
        memory: 2Gi
        cpu: 1000m
  
  backup:
    enabled: true
    schedule: "0 1 * * *"
    retention: "7d"

grafana:
  enabled: true
  replicas: 2
  admin:
    existingSecret: grafana-credentials
  database:
    type: postgres
    host: postgresql-primary
    name: grafana
  persistence:
    enabled: true
    size: 10Gi
  
  dashboards:
    salesforce:
      enabled: true
    collector:
      enabled: true
    infrastructure:
      enabled: true

prometheus:
  enabled: true
  replicas: 2
  retention: 30d
  storage:
    size: 50Gi
  
  alertmanager:
    enabled: true
    config:
      route:
        group_by: ['alertname', 'severity']
        group_wait: 30s
        group_interval: 5m
        repeat_interval: 12h
        receiver: 'web.hook'
      receivers:
      - name: 'web.hook'
        webhook_configs:
        - url: 'http://alertmanager-webhook:8080/webhook'

ingress:
  enabled: true
  className: nginx
  annotations:
    cert-manager.io/cluster-issuer: letsencrypt-prod
  hosts:
  - host: grafana.salesforce-logs.example.com
    paths:
    - path: /
      pathType: Prefix
      service: grafana
  tls:
  - secretName: grafana-tls
    hosts:
    - grafana.salesforce-logs.example.com

security:
  rbac:
    enabled: true
  networkPolicies:
    enabled: true
  podSecurityPolicy:
    enabled: true
  serviceAccount:
    create: true
    annotations: {}
```

### Environment-Specific Values

#### Development Environment
```yaml
# helm/salesforce-logs/values-dev.yaml
global:
  namespace: salesforce-logs-dev

collector:
  replicas: 1
  resources:
    requests:
      memory: 128Mi
      cpu: 50m
    limits:
      memory: 512Mi
      cpu: 250m
  autoscaling:
    enabled: false

postgresql:
  primary:
    resources:
      requests:
        memory: 512Mi
        cpu: 250m
      limits:
        memory: 1Gi
        cpu: 500m
    persistence:
      size: 20Gi
  readReplicas:
    enabled: false
  backup:
    enabled: false

grafana:
  replicas: 1
  persistence:
    size: 5Gi

prometheus:
  replicas: 1
  retention: 7d
  storage:
    size: 10Gi
```

#### Production Environment
```yaml
# helm/salesforce-logs/values-prod.yaml
global:
  namespace: salesforce-logs-prod

collector:
  replicas: 5
  resources:
    requests:
      memory: 512Mi
      cpu: 200m
    limits:
      memory: 2Gi
      cpu: 1000m
  autoscaling:
    enabled: true
    minReplicas: 3
    maxReplicas: 20
    targetCPUUtilizationPercentage: 60
    targetMemoryUtilizationPercentage: 70

postgresql:
  primary:
    resources:
      requests:
        memory: 2Gi
        cpu: 1000m
      limits:
        memory: 8Gi
        cpu: 4000m
    persistence:
      size: 500Gi
  readReplicas:
    enabled: true
    replicas: 2
    resources:
      requests:
        memory: 1Gi
        cpu: 500m
      limits:
        memory: 4Gi
        cpu: 2000m
  backup:
    enabled: true
    schedule: "0 1 * * *"
    retention: "30d"

prometheus:
  replicas: 3
  retention: 90d
  storage:
    size: 200Gi

security:
  networkPolicies:
    enabled: true
  podSecurityPolicy:
    enabled: true
```

## Design Patterns & Best Practices

### 1. Cloud-Native Patterns
- **Microservices Architecture**: Separate collector, storage, and monitoring
- **12-Factor App Principles**: Configuration via environment, stateless processes
- **Circuit Breaker Pattern**: Fault tolerance for external API calls
- **Bulkhead Pattern**: Resource isolation between components

### 2. Kubernetes Best Practices
- **Resource Limits**: All containers have resource requests/limits
- **Health Checks**: Liveness and readiness probes
- **Security Context**: Non-root containers, read-only filesystems
- **Service Accounts**: Least privilege access
- **Network Policies**: Micro-segmentation

### 3. Data Management Patterns
- **Event Sourcing**: Store events for audit trail
- **CQRS**: Separate read/write models for performance
- **Database Per Service**: Isolated data stores
- **Data Partitioning**: Time-based partitioning for logs

### 4. Observability Patterns
- **Golden Signals**: Latency, traffic, errors, saturation
- **Distributed Tracing**: Request correlation across services
- **Structured Logging**: JSON logs for better parsing
- **Metrics Aggregation**: Business and technical metrics

This architecture provides a solid foundation for a production-ready Salesforce logs collection system that is scalable, secure, and maintainable.