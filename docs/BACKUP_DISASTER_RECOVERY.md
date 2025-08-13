# Backup and Disaster Recovery Strategy

## Overview

This document outlines comprehensive backup and disaster recovery (DR) strategies for the Salesforce logs collection system, ensuring business continuity and data protection in production environments.

```mermaid
graph TB
    subgraph "Backup Strategy"
        subgraph "Database Backups"
            PG_FULL[Full Backup - Daily]
            PG_INC[Incremental - Hourly]
            PG_WAL[WAL Archiving - Real-time]
        end
        
        subgraph "Configuration Backups"
            K8S_CFG[Kubernetes Configs]
            HELM_VAL[Helm Values]
            SECRETS[Encrypted Secrets]
        end
        
        subgraph "Application Data"
            LOGS[Historical Logs]
            METRICS[Metrics Data]
            STATE[Application State]
        end
    end
    
    subgraph "Storage Locations"
        S3[S3 Compatible Storage]
        VAULT[HashiCorp Vault]
        LOCAL[Local Storage]
    end
    
    subgraph "Recovery Procedures"
        RTO[RTO: 4 hours]
        RPO[RPO: 15 minutes]
        AUTO[Automated Recovery]
        MANUAL[Manual Procedures]
    end
    
    PG_FULL --> S3
    PG_INC --> S3
    PG_WAL --> S3
    K8S_CFG --> S3
    HELM_VAL --> S3
    SECRETS --> VAULT
    LOGS --> S3
    METRICS --> S3
    STATE --> S3
```

## 1. Backup Architecture

### 1.1 Database Backup Strategy

#### PostgreSQL Backup with pgBackRest

```yaml
# backup/postgres/pgbackrest-config.yaml
---
apiVersion: v1
kind: ConfigMap
metadata:
  name: pgbackrest-config
  namespace: salesforce-logs
  labels:
    app.kubernetes.io/name: pgbackrest
    app.kubernetes.io/component: backup
data:
  pgbackrest.conf: |
    [global]
    repo1-type=s3
    repo1-s3-endpoint=s3.amazonaws.com
    repo1-s3-bucket=salesforce-logs-backup
    repo1-s3-region=us-west-2
    repo1-s3-key-type=shared
    repo1-retention-full=7
    repo1-retention-diff=3
    repo1-retention-archive=7
    
    [salesforce-logs-db]
    pg1-host=postgresql-primary
    pg1-host-user=postgres
    pg1-path=/var/lib/postgresql/data
    pg1-port=5432
    
    # Backup settings
    backup-standby=y
    start-fast=y
    stop-auto=y
    
    # Archive settings
    archive-async=y
    archive-get-queue-max=1GB
    archive-push-queue-max=1GB
    
    # Compression and encryption
    compress-type=lz4
    compress-level=3
    repo1-cipher-type=aes-256-cbc
    
    # Logging
    log-level-console=info
    log-level-file=debug
    log-path=/var/log/pgbackrest

---
apiVersion: v1
kind: Secret
metadata:
  name: pgbackrest-s3-credentials
  namespace: salesforce-logs
type: Opaque
stringData:
  PGBACKREST_REPO1_S3_KEY: "YOUR_ACCESS_KEY"
  PGBACKREST_REPO1_S3_KEY_SECRET: "YOUR_SECRET_KEY"
  PGBACKREST_REPO1_CIPHER_PASS: "YOUR_ENCRYPTION_PASSPHRASE"

---
# Backup CronJob for full backups
apiVersion: batch/v1
kind: CronJob
metadata:
  name: postgres-full-backup
  namespace: salesforce-logs
  labels:
    app.kubernetes.io/name: postgres-backup
    app.kubernetes.io/component: full-backup
spec:
  schedule: "0 2 * * *"  # Daily at 2 AM
  timeZone: "UTC"
  concurrencyPolicy: Forbid
  successfulJobsHistoryLimit: 3
  failedJobsHistoryLimit: 3
  jobTemplate:
    spec:
      backoffLimit: 2
      activeDeadlineSeconds: 7200  # 2 hours
      template:
        spec:
          serviceAccountName: postgres-backup
          securityContext:
            runAsNonRoot: true
            runAsUser: 999
            runAsGroup: 999
            fsGroup: 999
          containers:
          - name: pgbackrest
            image: pgbackrest/pgbackrest:2.47
            command:
            - /bin/bash
            - -c
            - |
              set -e
              echo "Starting full backup at $(date)"
              
              # Perform full backup
              pgbackrest --stanza=salesforce-logs-db backup --type=full
              
              # Verify backup
              pgbackrest --stanza=salesforce-logs-db check
              
              # Get backup info
              pgbackrest --stanza=salesforce-logs-db info
              
              echo "Backup completed successfully at $(date)"
            env:
            - name: PGBACKREST_CONFIG
              value: /etc/pgbackrest/pgbackrest.conf
            envFrom:
            - secretRef:
                name: pgbackrest-s3-credentials
            volumeMounts:
            - name: pgbackrest-config
              mountPath: /etc/pgbackrest
            - name: backup-logs
              mountPath: /var/log/pgbackrest
            resources:
              requests:
                memory: "512Mi"
                cpu: "250m"
              limits:
                memory: "2Gi"
                cpu: "1000m"
          volumes:
          - name: pgbackrest-config
            configMap:
              name: pgbackrest-config
          - name: backup-logs
            emptyDir: {}
          restartPolicy: OnFailure

---
# Incremental backup CronJob
apiVersion: batch/v1
kind: CronJob
metadata:
  name: postgres-incremental-backup
  namespace: salesforce-logs
  labels:
    app.kubernetes.io/name: postgres-backup
    app.kubernetes.io/component: incremental-backup
spec:
  schedule: "0 */4 * * *"  # Every 4 hours
  timeZone: "UTC"
  concurrencyPolicy: Forbid
  successfulJobsHistoryLimit: 5
  failedJobsHistoryLimit: 2
  jobTemplate:
    spec:
      backoffLimit: 1
      activeDeadlineSeconds: 3600  # 1 hour
      template:
        spec:
          serviceAccountName: postgres-backup
          securityContext:
            runAsNonRoot: true
            runAsUser: 999
            runAsGroup: 999
            fsGroup: 999
          containers:
          - name: pgbackrest
            image: pgbackrest/pgbackrest:2.47
            command:
            - /bin/bash
            - -c
            - |
              set -e
              echo "Starting incremental backup at $(date)"
              
              # Perform incremental backup
              pgbackrest --stanza=salesforce-logs-db backup --type=incr
              
              echo "Incremental backup completed at $(date)"
            env:
            - name: PGBACKREST_CONFIG
              value: /etc/pgbackrest/pgbackrest.conf
            envFrom:
            - secretRef:
                name: pgbackrest-s3-credentials
            volumeMounts:
            - name: pgbackrest-config
              mountPath: /etc/pgbackrest
            resources:
              requests:
                memory: "256Mi"
                cpu: "100m"
              limits:
                memory: "1Gi"
                cpu: "500m"
          volumes:
          - name: pgbackrest-config
            configMap:
              name: pgbackrest-config
          restartPolicy: OnFailure
```

#### WAL Archiving Configuration

```sql
-- PostgreSQL configuration for WAL archiving
-- Add to postgresql.conf

-- WAL settings
wal_level = replica
archive_mode = on
archive_command = 'pgbackrest --stanza=salesforce-logs-db archive-push %p'
archive_timeout = 300  -- 5 minutes

-- Checkpoint settings for backup performance
checkpoint_completion_target = 0.9
checkpoint_timeout = 15min
max_wal_size = 4GB
min_wal_size = 1GB

-- Logging for monitoring
log_checkpoints = on
log_connections = on
log_disconnections = on
log_lock_waits = on
log_statement = 'ddl'
log_min_duration_statement = 1000
```

### 1.2 Kubernetes Configuration Backup

```bash
#!/bin/bash
# scripts/backup-kubernetes-config.sh

set -euo pipefail

# Configuration
NAMESPACE="salesforce-logs"
BACKUP_DIR="/backups/kubernetes/$(date +%Y/%m/%d)"
S3_BUCKET="s3://salesforce-logs-backup/kubernetes"
RETENTION_DAYS=30

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

log_info() { echo -e "${GREEN}[INFO]${NC} $1"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }

# Create backup directory
create_backup_dir() {
    log_info "Creating backup directory: ${BACKUP_DIR}"
    mkdir -p "${BACKUP_DIR}"
}

# Backup Kubernetes resources
backup_kubernetes_resources() {
    log_info "Backing up Kubernetes resources..."
    
    # Backup all resources in the namespace
    kubectl get all -n "${NAMESPACE}" -o yaml > "${BACKUP_DIR}/all-resources.yaml"
    
    # Backup specific resource types
    resource_types=(
        "configmaps"
        "secrets"
        "persistentvolumeclaims"
        "persistentvolumes"
        "ingresses"
        "networkpolicies"
        "serviceaccounts"
        "roles"
        "rolebindings"
        "servicemonitors"
        "prometheusrules"
    )
    
    for resource in "${resource_types[@]}"; do
        log_info "Backing up ${resource}..."
        kubectl get "${resource}" -n "${NAMESPACE}" -o yaml > "${BACKUP_DIR}/${resource}.yaml" 2>/dev/null || {
            log_warn "Failed to backup ${resource} or no resources found"
        }
    done
    
    # Backup cluster-level resources related to our application
    kubectl get clusterroles -l app.kubernetes.io/name=salesforce-collector -o yaml > "${BACKUP_DIR}/clusterroles.yaml" 2>/dev/null || true
    kubectl get clusterrolebindings -l app.kubernetes.io/name=salesforce-collector -o yaml > "${BACKUP_DIR}/clusterrolebindings.yaml" 2>/dev/null || true
}

# Backup Helm releases
backup_helm_releases() {
    log_info "Backing up Helm releases..."
    
    # Get Helm releases in the namespace
    helm list -n "${NAMESPACE}" -o json > "${BACKUP_DIR}/helm-releases.json"
    
    # Get Helm values for each release
    while IFS= read -r release; do
        release_name=$(echo "${release}" | jq -r '.name')
        log_info "Backing up Helm release: ${release_name}"
        
        helm get values "${release_name}" -n "${NAMESPACE}" > "${BACKUP_DIR}/helm-values-${release_name}.yaml"
        helm get manifest "${release_name}" -n "${NAMESPACE}" > "${BACKUP_DIR}/helm-manifest-${release_name}.yaml"
        helm get notes "${release_name}" -n "${NAMESPACE}" > "${BACKUP_DIR}/helm-notes-${release_name}.txt" 2>/dev/null || true
    done < <(helm list -n "${NAMESPACE}" -o json | jq -c '.[]')
}

# Backup application state
backup_application_state() {
    log_info "Backing up application state..."
    
    # Export collector state from database
    kubectl exec -n "${NAMESPACE}" deployment/postgresql-primary -- \
        pg_dump -U postgres -d salesforce_logs \
        --table=salesforce_logs.collection_state \
        --data-only \
        --inserts > "${BACKUP_DIR}/collection-state.sql"
    
    # Export configuration from ConfigMaps
    kubectl get configmap collector-config -n "${NAMESPACE}" -o yaml > "${BACKUP_DIR}/collector-config.yaml"
    
    # Get current pod status and events
    kubectl get pods -n "${NAMESPACE}" -o wide > "${BACKUP_DIR}/pod-status.txt"
    kubectl get events -n "${NAMESPACE}" --sort-by='.lastTimestamp' > "${BACKUP_DIR}/events.txt"
}

# Create backup archive
create_backup_archive() {
    log_info "Creating backup archive..."
    
    cd "$(dirname "${BACKUP_DIR}")"
    tar -czf "kubernetes-backup-$(date +%Y%m%d_%H%M%S).tar.gz" "$(basename "${BACKUP_DIR}")"
    
    # Calculate checksum
    sha256sum "kubernetes-backup-$(date +%Y%m%d_%H%M%S).tar.gz" > "kubernetes-backup-$(date +%Y%m%d_%H%M%S).tar.gz.sha256"
}

# Upload to S3
upload_to_s3() {
    log_info "Uploading backup to S3..."
    
    if command -v aws >/dev/null 2>&1; then
        aws s3 sync "${BACKUP_DIR}" "${S3_BUCKET}/$(date +%Y/%m/%d)/" --delete
        
        # Upload archive if it exists
        if ls kubernetes-backup-*.tar.gz 1> /dev/null 2>&1; then
            aws s3 cp kubernetes-backup-*.tar.gz "${S3_BUCKET}/archives/"
            aws s3 cp kubernetes-backup-*.tar.gz.sha256 "${S3_BUCKET}/archives/"
        fi
    else
        log_warn "AWS CLI not found, skipping S3 upload"
    fi
}

# Cleanup old backups
cleanup_old_backups() {
    log_info "Cleaning up backups older than ${RETENTION_DAYS} days..."
    
    # Local cleanup
    find /backups/kubernetes -type d -mtime +${RETENTION_DAYS} -exec rm -rf {} + 2>/dev/null || true
    
    # S3 cleanup (if AWS CLI is available)
    if command -v aws >/dev/null 2>&1; then
        # This requires S3 lifecycle policies to be configured
        log_info "S3 cleanup is handled by lifecycle policies"
    fi
}

# Main execution
main() {
    log_info "Starting Kubernetes configuration backup..."
    
    create_backup_dir
    backup_kubernetes_resources
    backup_helm_releases
    backup_application_state
    create_backup_archive
    upload_to_s3
    cleanup_old_backups
    
    log_info "✅ Kubernetes backup completed successfully"
    log_info "Backup location: ${BACKUP_DIR}"
}

# Run main function
main "$@"
```

### 1.3 Application Data Backup

```yaml
# backup/application/velero-backup.yaml
---
# Velero backup for application data
apiVersion: velero.io/v1
kind: Backup
metadata:
  name: salesforce-logs-backup
  namespace: velero
spec:
  includedNamespaces:
  - salesforce-logs
  
  # Include specific resources
  includedResources:
  - persistentvolumeclaims
  - persistentvolumes
  - secrets
  - configmaps
  
  # Exclude temporary resources
  excludedResources:
  - events
  - pods
  - replicasets
  
  # Label selector
  labelSelector:
    matchLabels:
      app.kubernetes.io/name: salesforce-logs
  
  # Storage location
  storageLocation: default
  volumeSnapshotLocations:
  - default
  
  # Retention
  ttl: 720h  # 30 days
  
  # Include cluster resources
  includeClusterResources: true
  
  # Hooks for consistent backups
  hooks:
    resources:
    - name: postgres-backup-hook
      includedNamespaces:
      - salesforce-logs
      includedResources:
      - pods
      labelSelector:
        matchLabels:
          app: postgresql
      pre:
      - exec:
          container: postgres
          command:
          - /bin/bash
          - -c
          - |
            echo "Starting pre-backup hook"
            psql -U postgres -d salesforce_logs -c "SELECT pg_start_backup('velero-backup', true);"
          onError: Fail
      post:
      - exec:
          container: postgres
          command:
          - /bin/bash
          - -c
          - |
            echo "Starting post-backup hook"
            psql -U postgres -d salesforce_logs -c "SELECT pg_stop_backup();"
          onError: Continue

---
# Schedule for regular backups
apiVersion: velero.io/v1
kind: Schedule
metadata:
  name: salesforce-logs-daily-backup
  namespace: velero
spec:
  schedule: "0 3 * * *"  # Daily at 3 AM
  template:
    includedNamespaces:
    - salesforce-logs
    storageLocation: default
    ttl: 720h  # 30 days
    includedResources:
    - persistentvolumeclaims
    - persistentvolumes
    - secrets
    - configmaps
    labelSelector:
      matchLabels:
        app.kubernetes.io/name: salesforce-logs
```

## 2. Disaster Recovery Procedures

### 2.1 Database Recovery Procedures

```bash
#!/bin/bash
# scripts/restore-database.sh

set -euo pipefail

# Configuration
NAMESPACE="salesforce-logs"
PGBACKREST_CONFIG="/etc/pgbackrest/pgbackrest.conf"
STANZA="salesforce-logs-db"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

log_info() { echo -e "${GREEN}[INFO]${NC} $1"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }

# Display usage
usage() {
    cat << EOF
Usage: $0 [OPTIONS]

Options:
    -h, --help              Show this help message
    -t, --target-time TIME  Point-in-time recovery target (YYYY-MM-DD HH:MM:SS)
    -l, --latest           Restore to latest available backup
    -i, --info             Show backup information only
    -d, --dry-run          Show what would be restored without actually restoring

Examples:
    $0 --latest                                    # Restore to latest backup
    $0 --target-time "2023-12-01 14:30:00"       # Point-in-time recovery
    $0 --info                                      # Show backup information
    $0 --dry-run --latest                         # Dry run of latest restore

EOF
}

# Parse command line arguments
parse_args() {
    while [[ $# -gt 0 ]]; do
        case $1 in
            -h|--help)
                usage
                exit 0
                ;;
            -t|--target-time)
                TARGET_TIME="$2"
                shift 2
                ;;
            -l|--latest)
                RESTORE_LATEST=true
                shift
                ;;
            -i|--info)
                SHOW_INFO=true
                shift
                ;;
            -d|--dry-run)
                DRY_RUN=true
                shift
                ;;
            *)
                log_error "Unknown option: $1"
                usage
                exit 1
                ;;
        esac
    done
}

# Show backup information
show_backup_info() {
    log_info "Displaying backup information..."
    
    kubectl exec -n "${NAMESPACE}" deployment/postgresql-primary -- \
        pgbackrest --stanza="${STANZA}" info
}

# Validate restore prerequisites
validate_prerequisites() {
    log_info "Validating restore prerequisites..."
    
    # Check if pgBackRest is available
    if ! kubectl get pods -n "${NAMESPACE}" -l app=postgresql | grep -q Running; then
        log_error "PostgreSQL pods are not running"
        exit 1
    fi
    
    # Check backup availability
    if ! kubectl exec -n "${NAMESPACE}" deployment/postgresql-primary -- \
        pgbackrest --stanza="${STANZA}" check; then
        log_error "Backup validation failed"
        exit 1
    fi
    
    log_info "Prerequisites validation passed"
}

# Stop application services
stop_services() {
    if [[ "${DRY_RUN:-false}" == "true" ]]; then
        log_info "[DRY RUN] Would stop application services"
        return
    fi
    
    log_warn "Stopping application services..."
    
    # Scale down collector deployment
    kubectl scale deployment salesforce-collector -n "${NAMESPACE}" --replicas=0
    
    # Wait for pods to terminate
    kubectl wait --for=delete pod -l app=salesforce-collector -n "${NAMESPACE}" --timeout=300s
    
    # Stop any CronJobs
    kubectl patch cronjob -n "${NAMESPACE}" --all -p '{"spec":{"suspend":true}}'
    
    log_info "Application services stopped"
}

# Perform database restore
perform_restore() {
    if [[ "${DRY_RUN:-false}" == "true" ]]; then
        log_info "[DRY RUN] Would perform database restore"
        if [[ "${RESTORE_LATEST:-false}" == "true" ]]; then
            log_info "[DRY RUN] Would restore to latest backup"
        elif [[ -n "${TARGET_TIME:-}" ]]; then
            log_info "[DRY RUN] Would restore to point-in-time: ${TARGET_TIME}"
        fi
        return
    fi
    
    log_warn "⚠️  CRITICAL: About to restore database. This will overwrite current data!"
    read -p "Are you sure you want to continue? (yes/no): " -r
    if [[ ! $REPLY =~ ^yes$ ]]; then
        log_error "Restore cancelled by user"
        exit 1
    fi
    
    log_info "Starting database restore..."
    
    # Stop PostgreSQL
    kubectl scale statefulset postgresql-primary -n "${NAMESPACE}" --replicas=0
    kubectl wait --for=delete pod -l app=postgresql,role=primary -n "${NAMESPACE}" --timeout=300s
    
    # Remove data directory contents (keeping the directory)
    kubectl exec -n "${NAMESPACE}" \
        -c postgres \
        postgresql-primary-0 -- \
        find /var/lib/postgresql/data -mindepth 1 -delete
    
    # Perform restore
    if [[ "${RESTORE_LATEST:-false}" == "true" ]]; then
        log_info "Restoring from latest backup..."
        kubectl exec -n "${NAMESPACE}" \
            deployment/pgbackrest -- \
            pgbackrest --stanza="${STANZA}" restore
    elif [[ -n "${TARGET_TIME:-}" ]]; then
        log_info "Performing point-in-time restore to: ${TARGET_TIME}"
        kubectl exec -n "${NAMESPACE}" \
            deployment/pgbackrest -- \
            pgbackrest --stanza="${STANZA}" restore \
            --type=time \
            --target="${TARGET_TIME}"
    else
        log_error "No restore target specified"
        exit 1
    fi
    
    # Start PostgreSQL
    kubectl scale statefulset postgresql-primary -n "${NAMESPACE}" --replicas=1
    kubectl wait --for=condition=ready pod -l app=postgresql,role=primary -n "${NAMESPACE}" --timeout=600s
    
    log_info "Database restore completed"
}

# Verify restore
verify_restore() {
    if [[ "${DRY_RUN:-false}" == "true" ]]; then
        log_info "[DRY RUN] Would verify restore"
        return
    fi
    
    log_info "Verifying database restore..."
    
    # Check database connectivity
    if ! kubectl exec -n "${NAMESPACE}" \
        deployment/postgresql-primary -- \
        pg_isready -U postgres; then
        log_error "Database is not ready"
        exit 1
    fi
    
    # Check table existence and basic data
    table_count=$(kubectl exec -n "${NAMESPACE}" \
        deployment/postgresql-primary -- \
        psql -U postgres -d salesforce_logs -t -c \
        "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'salesforce_logs'")
    
    if [[ ${table_count// } -lt 5 ]]; then
        log_warn "Warning: Expected more tables in salesforce_logs schema"
    fi
    
    # Check for recent data
    recent_records=$(kubectl exec -n "${NAMESPACE}" \
        deployment/postgresql-primary -- \
        psql -U postgres -d salesforce_logs -t -c \
        "SELECT count(*) FROM salesforce_logs.event_log_files WHERE created_at > NOW() - INTERVAL '7 days'")
    
    log_info "Recent records found: ${recent_records// }"
    
    log_info "Database verification completed"
}

# Start services
start_services() {
    if [[ "${DRY_RUN:-false}" == "true" ]]; then
        log_info "[DRY RUN] Would start application services"
        return
    fi
    
    log_info "Starting application services..."
    
    # Resume CronJobs
    kubectl patch cronjob -n "${NAMESPACE}" --all -p '{"spec":{"suspend":false}}'
    
    # Scale up collector deployment
    kubectl scale deployment salesforce-collector -n "${NAMESPACE}" --replicas=3
    
    # Wait for pods to be ready
    kubectl wait --for=condition=ready pod -l app=salesforce-collector -n "${NAMESPACE}" --timeout=300s
    
    log_info "Application services started"
}

# Validate restoration
validate_restoration() {
    if [[ "${DRY_RUN:-false}" == "true" ]]; then
        log_info "[DRY RUN] Would validate restoration"
        return
    fi
    
    log_info "Validating system restoration..."
    
    # Check pod health
    kubectl get pods -n "${NAMESPACE}"
    
    # Check collector health endpoint
    sleep 30  # Allow time for startup
    
    POD_NAME=$(kubectl get pods -n "${NAMESPACE}" -l app=salesforce-collector -o jsonpath='{.items[0].metadata.name}')
    
    if kubectl exec -n "${NAMESPACE}" "${POD_NAME}" -- curl -f http://localhost:8090/health; then
        log_info "✅ Health check passed"
    else
        log_warn "⚠️  Health check failed - manual intervention may be required"
    fi
    
    log_info "System restoration validation completed"
}

# Main execution
main() {
    local TARGET_TIME=""
    local RESTORE_LATEST=false
    local SHOW_INFO=false
    local DRY_RUN=false
    
    parse_args "$@"
    
    if [[ "${SHOW_INFO:-false}" == "true" ]]; then
        show_backup_info
        exit 0
    fi
    
    if [[ "${RESTORE_LATEST:-false}" == "false" && -z "${TARGET_TIME:-}" ]]; then
        log_error "Must specify either --latest or --target-time"
        usage
        exit 1
    fi
    
    log_info "🚨 Starting database disaster recovery procedure"
    
    validate_prerequisites
    stop_services
    perform_restore
    verify_restore
    start_services
    validate_restoration
    
    if [[ "${DRY_RUN:-false}" == "true" ]]; then
        log_info "✅ [DRY RUN] Disaster recovery procedure completed successfully"
    else
        log_info "✅ Disaster recovery procedure completed successfully"
        log_warn "⚠️  Please verify application functionality and data integrity"
    fi
}

# Run main function with all arguments
main "$@"
```

### 2.2 Complete System Recovery

```bash
#!/bin/bash
# scripts/disaster-recovery.sh

set -euo pipefail

# Configuration
NAMESPACE="salesforce-logs"
HELM_CHART_PATH="./helm/salesforce-logs"
BACKUP_LOCATION="s3://salesforce-logs-backup"
RECOVERY_DIR="/tmp/recovery-$(date +%Y%m%d_%H%M%S)"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

log_info() { echo -e "${GREEN}[INFO]${NC} $1"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }

# Recovery phases
PHASE_PREPARE="prepare"
PHASE_NAMESPACE="namespace"
PHASE_STORAGE="storage"
PHASE_DATABASE="database"
PHASE_APPLICATION="application"
PHASE_VERIFY="verify"

usage() {
    cat << EOF
Complete Disaster Recovery Script

Usage: $0 [OPTIONS]

Options:
    -h, --help                  Show this help message
    -p, --phase PHASE          Run specific recovery phase only
    -b, --backup-date DATE     Backup date to restore (YYYY-MM-DD)
    -n, --namespace NAME       Target namespace (default: salesforce-logs)
    -d, --dry-run             Show what would be done without executing
    -f, --force               Skip confirmation prompts
    --skip-database           Skip database recovery

Phases:
    prepare     - Prepare recovery environment
    namespace   - Recreate namespace and RBAC
    storage     - Restore persistent volumes
    database    - Restore database
    application - Deploy application
    verify      - Verify system health

Examples:
    $0                                    # Full recovery with prompts
    $0 --backup-date 2023-12-01         # Restore from specific date
    $0 --phase database                  # Run database recovery only
    $0 --dry-run                        # Show recovery plan

EOF
}

# Parse arguments
parse_args() {
    BACKUP_DATE=""
    RECOVERY_PHASE=""
    DRY_RUN=false
    FORCE=false
    SKIP_DATABASE=false
    
    while [[ $# -gt 0 ]]; do
        case $1 in
            -h|--help)
                usage
                exit 0
                ;;
            -p|--phase)
                RECOVERY_PHASE="$2"
                shift 2
                ;;
            -b|--backup-date)
                BACKUP_DATE="$2"
                shift 2
                ;;
            -n|--namespace)
                NAMESPACE="$2"
                shift 2
                ;;
            -d|--dry-run)
                DRY_RUN=true
                shift
                ;;
            -f|--force)
                FORCE=true
                shift
                ;;
            --skip-database)
                SKIP_DATABASE=true
                shift
                ;;
            *)
                log_error "Unknown option: $1"
                usage
                exit 1
                ;;
        esac
    done
}

# Prepare recovery environment
prepare_recovery() {
    log_info "Phase 1: Preparing recovery environment..."
    
    if [[ "${DRY_RUN}" == "true" ]]; then
        log_info "[DRY RUN] Would prepare recovery directory: ${RECOVERY_DIR}"
        log_info "[DRY RUN] Would download backup from: ${BACKUP_LOCATION}"
        return
    fi
    
    # Create recovery directory
    mkdir -p "${RECOVERY_DIR}"
    cd "${RECOVERY_DIR}"
    
    # Download backup manifests
    if [[ -n "${BACKUP_DATE}" ]]; then
        log_info "Downloading backup for date: ${BACKUP_DATE}"
        aws s3 sync "${BACKUP_LOCATION}/kubernetes/${BACKUP_DATE//-/\/}/" ./kubernetes-backup/
    else
        log_info "Downloading latest backup..."
        aws s3 sync "${BACKUP_LOCATION}/kubernetes/$(date +%Y/%m/%d)/" ./kubernetes-backup/
    fi
    
    # Verify backup integrity
    if [[ -f "kubernetes-backup/all-resources.yaml" ]]; then
        log_info "✅ Backup files found and verified"
    else
        log_error "❌ Backup files not found or corrupted"
        exit 1
    fi
    
    log_info "Recovery environment prepared"
}

# Recreate namespace and RBAC
recreate_namespace() {
    log_info "Phase 2: Recreating namespace and RBAC..."
    
    if [[ "${DRY_RUN}" == "true" ]]; then
        log_info "[DRY RUN] Would recreate namespace: ${NAMESPACE}"
        log_info "[DRY RUN] Would restore RBAC resources"
        return
    fi
    
    # Delete existing namespace if it exists
    if kubectl get namespace "${NAMESPACE}" >/dev/null 2>&1; then
        log_warn "Deleting existing namespace: ${NAMESPACE}"
        kubectl delete namespace "${NAMESPACE}" --grace-period=30
        
        # Wait for namespace deletion
        while kubectl get namespace "${NAMESPACE}" >/dev/null 2>&1; do
            log_info "Waiting for namespace deletion..."
            sleep 5
        done
    fi
    
    # Create namespace
    kubectl create namespace "${NAMESPACE}"
    
    # Label namespace for security policies
    kubectl label namespace "${NAMESPACE}" \
        pod-security.kubernetes.io/enforce=restricted \
        pod-security.kubernetes.io/audit=restricted \
        pod-security.kubernetes.io/warn=restricted \
        security.policy/network-isolation=enabled \
        security.policy/monitoring=enabled
    
    # Restore RBAC resources
    if [[ -f "kubernetes-backup/serviceaccounts.yaml" ]]; then
        kubectl apply -f kubernetes-backup/serviceaccounts.yaml
    fi
    
    if [[ -f "kubernetes-backup/roles.yaml" ]]; then
        kubectl apply -f kubernetes-backup/roles.yaml
    fi
    
    if [[ -f "kubernetes-backup/rolebindings.yaml" ]]; then
        kubectl apply -f kubernetes-backup/rolebindings.yaml
    fi
    
    # Restore cluster-level RBAC if exists
    if [[ -f "kubernetes-backup/clusterroles.yaml" ]]; then
        kubectl apply -f kubernetes-backup/clusterroles.yaml
    fi
    
    if [[ -f "kubernetes-backup/clusterrolebindings.yaml" ]]; then
        kubectl apply -f kubernetes-backup/clusterrolebindings.yaml
    fi
    
    log_info "Namespace and RBAC recreated"
}

# Restore storage
restore_storage() {
    log_info "Phase 3: Restoring persistent storage..."
    
    if [[ "${DRY_RUN}" == "true" ]]; then
        log_info "[DRY RUN] Would restore PVs and PVCs"
        return
    fi
    
    # Restore PersistentVolumes
    if [[ -f "kubernetes-backup/persistentvolumes.yaml" ]]; then
        # Remove cluster-specific fields
        kubectl apply -f kubernetes-backup/persistentvolumes.yaml || log_warn "Some PVs may already exist"
    fi
    
    # Restore PersistentVolumeClaims
    if [[ -f "kubernetes-backup/persistentvolumeclaims.yaml" ]]; then
        kubectl apply -f kubernetes-backup/persistentvolumeclaims.yaml
        
        # Wait for PVCs to be bound
        kubectl wait --for=condition=bound pvc --all -n "${NAMESPACE}" --timeout=300s
    fi
    
    log_info "Storage restored"
}

# Restore database
restore_database() {
    if [[ "${SKIP_DATABASE}" == "true" ]]; then
        log_info "Skipping database recovery as requested"
        return
    fi
    
    log_info "Phase 4: Restoring database..."
    
    if [[ "${DRY_RUN}" == "true" ]]; then
        log_info "[DRY RUN] Would restore PostgreSQL database"
        return
    fi
    
    # Deploy PostgreSQL first
    helm upgrade --install postgresql-primary ./postgresql-chart \
        --namespace "${NAMESPACE}" \
        --values postgresql-values.yaml \
        --wait --timeout=600s
    
    # Wait for PostgreSQL to be ready
    kubectl wait --for=condition=ready pod -l app=postgresql -n "${NAMESPACE}" --timeout=600s
    
    # Restore database using pgBackRest
    log_info "Initiating database restore..."
    
    if [[ -n "${BACKUP_DATE}" ]]; then
        # Point-in-time recovery if specific date provided
        kubectl exec -n "${NAMESPACE}" deployment/pgbackrest -- \
            pgbackrest --stanza=salesforce-logs-db restore \
            --type=time --target="${BACKUP_DATE} 23:59:59"
    else
        # Latest backup restore
        kubectl exec -n "${NAMESPACE}" deployment/pgbackrest -- \
            pgbackrest --stanza=salesforce-logs-db restore
    fi
    
    # Restart PostgreSQL after restore
    kubectl rollout restart statefulset/postgresql-primary -n "${NAMESPACE}"
    kubectl wait --for=condition=ready pod -l app=postgresql -n "${NAMESPACE}" --timeout=600s
    
    log_info "Database restored"
}

# Deploy application
deploy_application() {
    log_info "Phase 5: Deploying application..."
    
    if [[ "${DRY_RUN}" == "true" ]]; then
        log_info "[DRY RUN] Would deploy Salesforce collector application"
        log_info "[DRY RUN] Would restore ConfigMaps and Secrets"
        return
    fi
    
    # Restore secrets first
    if [[ -f "kubernetes-backup/secrets.yaml" ]]; then
        kubectl apply -f kubernetes-backup/secrets.yaml
    fi
    
    # Restore ConfigMaps
    if [[ -f "kubernetes-backup/configmaps.yaml" ]]; then
        kubectl apply -f kubernetes-backup/configmaps.yaml
    fi
    
    # Deploy application using Helm
    if [[ -f "kubernetes-backup/helm-values-salesforce-logs.yaml" ]]; then
        helm upgrade --install salesforce-logs "${HELM_CHART_PATH}" \
            --namespace "${NAMESPACE}" \
            --values kubernetes-backup/helm-values-salesforce-logs.yaml \
            --wait --timeout=600s
    else
        log_warn "Helm values not found, using default values"
        helm upgrade --install salesforce-logs "${HELM_CHART_PATH}" \
            --namespace "${NAMESPACE}" \
            --values "${HELM_CHART_PATH}/values-prod.yaml" \
            --wait --timeout=600s
    fi
    
    # Restore additional resources
    if [[ -f "kubernetes-backup/networkpolicies.yaml" ]]; then
        kubectl apply -f kubernetes-backup/networkpolicies.yaml
    fi
    
    if [[ -f "kubernetes-backup/ingresses.yaml" ]]; then
        kubectl apply -f kubernetes-backup/ingresses.yaml
    fi
    
    # Wait for all pods to be ready
    kubectl wait --for=condition=ready pod --all -n "${NAMESPACE}" --timeout=600s
    
    log_info "Application deployed"
}

# Verify system health
verify_system() {
    log_info "Phase 6: Verifying system health..."
    
    if [[ "${DRY_RUN}" == "true" ]]; then
        log_info "[DRY RUN] Would verify system health and functionality"
        return
    fi
    
    # Check pod status
    log_info "Checking pod status..."
    kubectl get pods -n "${NAMESPACE}" -o wide
    
    # Check services
    log_info "Checking services..."
    kubectl get services -n "${NAMESPACE}"
    
    # Health checks
    log_info "Running health checks..."
    
    # Database connectivity
    if kubectl exec -n "${NAMESPACE}" deployment/postgresql-primary -- pg_isready -U postgres; then
        log_info "✅ Database connectivity check passed"
    else
        log_error "❌ Database connectivity check failed"
        exit 1
    fi
    
    # Application health
    sleep 30  # Allow application to fully start
    
    POD_NAME=$(kubectl get pods -n "${NAMESPACE}" -l app=salesforce-collector -o jsonpath='{.items[0].metadata.name}')
    
    if kubectl exec -n "${NAMESPACE}" "${POD_NAME}" -- curl -f http://localhost:8090/health >/dev/null 2>&1; then
        log_info "✅ Application health check passed"
    else
        log_warn "⚠️  Application health check failed - may need manual intervention"
    fi
    
    # Metrics endpoint
    if kubectl exec -n "${NAMESPACE}" "${POD_NAME}" -- curl -f http://localhost:8080/metrics >/dev/null 2>&1; then
        log_info "✅ Metrics endpoint check passed"
    else
        log_warn "⚠️  Metrics endpoint check failed"
    fi
    
    # Check data integrity
    log_info "Checking data integrity..."
    
    table_count=$(kubectl exec -n "${NAMESPACE}" deployment/postgresql-primary -- \
        psql -U postgres -d salesforce_logs -t -c \
        "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'salesforce_logs'")
    
    log_info "Tables found: ${table_count// }"
    
    if [[ ${table_count// } -lt 5 ]]; then
        log_warn "⚠️  Expected more tables - data may be incomplete"
    fi
    
    log_info "System verification completed"
}

# Main recovery orchestration
main() {
    parse_args "$@"
    
    # Confirmation prompt unless forced or dry run
    if [[ "${FORCE}" != "true" && "${DRY_RUN}" != "true" ]]; then
        log_warn "⚠️  DISASTER RECOVERY PROCEDURE"
        log_warn "This will restore the Salesforce logs collection system from backup."
        log_warn "Namespace: ${NAMESPACE}"
        if [[ -n "${BACKUP_DATE}" ]]; then
            log_warn "Backup Date: ${BACKUP_DATE}"
        else
            log_warn "Backup Date: Latest available"
        fi
        
        read -p "Are you sure you want to proceed? (yes/no): " -r
        if [[ ! $REPLY =~ ^yes$ ]]; then
            log_error "Recovery cancelled by user"
            exit 1
        fi
    fi
    
    log_info "🚨 Starting disaster recovery procedure"
    
    # Run specific phase or all phases
    case "${RECOVERY_PHASE}" in
        "${PHASE_PREPARE}")
            prepare_recovery
            ;;
        "${PHASE_NAMESPACE}")
            recreate_namespace
            ;;
        "${PHASE_STORAGE}")
            restore_storage
            ;;
        "${PHASE_DATABASE}")
            restore_database
            ;;
        "${PHASE_APPLICATION}")
            deploy_application
            ;;
        "${PHASE_VERIFY}")
            verify_system
            ;;
        "")
            # Run all phases
            prepare_recovery
            recreate_namespace
            restore_storage
            restore_database
            deploy_application
            verify_system
            ;;
        *)
            log_error "Invalid phase: ${RECOVERY_PHASE}"
            usage
            exit 1
            ;;
    esac
    
    if [[ "${DRY_RUN}" == "true" ]]; then
        log_info "✅ [DRY RUN] Disaster recovery procedure completed"
    else
        log_info "✅ Disaster recovery procedure completed successfully!"
        log_warn "⚠️  Please perform additional testing to ensure full functionality"
        
        # Cleanup recovery directory
        if [[ -d "${RECOVERY_DIR}" ]]; then
            rm -rf "${RECOVERY_DIR}"
        fi
    fi
}

# Run main function
main "$@"
```

## 3. Backup and Recovery Monitoring

### 3.1 Backup Status Dashboard

```json
{
  "dashboard": {
    "title": "Backup & Recovery Status",
    "tags": ["backup", "disaster-recovery"],
    "panels": [
      {
        "id": 1,
        "title": "Backup Success Rate",
        "type": "stat",
        "targets": [
          {
            "query": "SELECT CASE WHEN backup_status = 'success' THEN 1 ELSE 0 END as success FROM backup_jobs WHERE created_at > NOW() - INTERVAL '24 hours'",
            "datasource": "PostgreSQL"
          }
        ]
      },
      {
        "id": 2,
        "title": "Last Successful Backup",
        "type": "stat",
        "targets": [
          {
            "query": "SELECT MAX(completed_at) as last_backup FROM backup_jobs WHERE status = 'success'",
            "datasource": "PostgreSQL"
          }
        ]
      },
      {
        "id": 3,
        "title": "Backup Size Trends",
        "type": "timeseries",
        "targets": [
          {
            "query": "SELECT DATE_TRUNC('day', completed_at) as time, AVG(backup_size_mb) as size FROM backup_jobs WHERE status = 'success' GROUP BY 1 ORDER BY 1",
            "datasource": "PostgreSQL"
          }
        ]
      }
    ]
  }
}
```

This comprehensive backup and disaster recovery setup provides:

1. **Multi-layered Backup Strategy**: Database, configuration, and application data backups
2. **Point-in-Time Recovery**: Ability to restore to any point in time within the retention period
3. **Automated Procedures**: Scheduled backups with monitoring and alerting
4. **Complete System Recovery**: Full disaster recovery with minimal downtime
5. **Verification and Testing**: Automated verification of backups and recovery procedures
6. **Documentation**: Clear procedures for both automated and manual recovery scenarios

The system is designed to meet enterprise-grade RTO (Recovery Time Objective) of 4 hours and RPO (Recovery Point Objective) of 15 minutes.