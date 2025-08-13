# Security Best Practices & RBAC Configuration

## Security Architecture Overview

```mermaid
graph TB
    subgraph "Security Layers"
        subgraph "Network Security"
            NP[Network Policies]
            IG[Ingress Controller + WAF]
            TLS[TLS/SSL Encryption]
        end
        
        subgraph "Identity & Access"
            SA[Service Accounts]
            RBAC[RBAC Policies]
            PSP[Pod Security Policies]
            SC[Security Contexts]
        end
        
        subgraph "Data Security"
            ENC[Data Encryption]
            SEC[Secrets Management]
            VAULT[External Secrets]
        end
        
        subgraph "Runtime Security"
            PSS[Pod Security Standards]
            ADM[Admission Controllers]
            POL[Policy Enforcement]
        end
    end
    
    subgraph "Monitoring & Audit"
        LOG[Audit Logging]
        MON[Security Monitoring]
        ALERT[Security Alerts]
    end
```

## 1. RBAC Configuration

### Service Account and RBAC for Collector

```yaml
# security/rbac/collector-rbac.yaml
---
apiVersion: v1
kind: ServiceAccount
metadata:
  name: salesforce-collector
  namespace: salesforce-logs
  labels:
    app.kubernetes.io/name: salesforce-collector
    app.kubernetes.io/component: collector
automountServiceAccountToken: true

---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  namespace: salesforce-logs
  name: salesforce-collector-role
  labels:
    app.kubernetes.io/name: salesforce-collector
    app.kubernetes.io/component: rbac
rules:
# ConfigMap permissions for configuration and state
- apiGroups: [""]
  resources: ["configmaps"]
  verbs: ["get", "list", "create", "update", "patch"]
  resourceNames: ["collector-config", "collection-state"]

# Secret permissions for credentials (read-only)
- apiGroups: [""]
  resources: ["secrets"]
  verbs: ["get", "list"]
  resourceNames: ["salesforce-credentials", "database-credentials"]

# Pod permissions for self-inspection
- apiGroups: [""]
  resources: ["pods"]
  verbs: ["get", "list"]

# Event permissions for logging
- apiGroups: [""]
  resources: ["events"]
  verbs: ["create"]

# Lease permissions for leader election (if using multiple replicas)
- apiGroups: ["coordination.k8s.io"]
  resources: ["leases"]
  verbs: ["get", "list", "create", "update", "patch"]

---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: salesforce-collector-rolebinding
  namespace: salesforce-logs
  labels:
    app.kubernetes.io/name: salesforce-collector
    app.kubernetes.io/component: rbac
subjects:
- kind: ServiceAccount
  name: salesforce-collector
  namespace: salesforce-logs
roleRef:
  kind: Role
  name: salesforce-collector-role
  apiGroup: rbac.authorization.k8s.io

---
# Monitoring service account
apiVersion: v1
kind: ServiceAccount
metadata:
  name: salesforce-monitoring
  namespace: salesforce-logs
  labels:
    app.kubernetes.io/name: salesforce-monitoring
    app.kubernetes.io/component: monitoring
automountServiceAccountToken: true

---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  namespace: salesforce-logs
  name: salesforce-monitoring-role
rules:
# Pod and service discovery for Prometheus
- apiGroups: [""]
  resources: ["pods", "services", "endpoints"]
  verbs: ["get", "list", "watch"]

# ConfigMap access for dashboard provisioning
- apiGroups: [""]
  resources: ["configmaps"]
  verbs: ["get", "list", "watch"]

# ServiceMonitor access (if using Prometheus Operator)
- apiGroups: ["monitoring.coreos.com"]
  resources: ["servicemonitors", "prometheusrules"]
  verbs: ["get", "list", "watch", "create", "update", "patch"]

---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: salesforce-monitoring-rolebinding
  namespace: salesforce-logs
subjects:
- kind: ServiceAccount
  name: salesforce-monitoring
  namespace: salesforce-logs
roleRef:
  kind: Role
  name: salesforce-monitoring-role
  apiGroup: rbac.authorization.k8s.io

---
# Admin service account for deployment and maintenance
apiVersion: v1
kind: ServiceAccount
metadata:
  name: salesforce-admin
  namespace: salesforce-logs
  labels:
    app.kubernetes.io/name: salesforce-admin
    app.kubernetes.io/component: admin
automountServiceAccountToken: false  # Only mount when needed

---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  namespace: salesforce-logs
  name: salesforce-admin-role
rules:
# Full access within the namespace for administration
- apiGroups: [""]
  resources: ["*"]
  verbs: ["*"]

- apiGroups: ["apps"]
  resources: ["*"]
  verbs: ["*"]

- apiGroups: ["batch"]
  resources: ["*"]
  verbs: ["*"]

- apiGroups: ["networking.k8s.io"]
  resources: ["networkpolicies"]
  verbs: ["*"]

- apiGroups: ["monitoring.coreos.com"]
  resources: ["*"]
  verbs: ["*"]

---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: salesforce-admin-rolebinding
  namespace: salesforce-logs
subjects:
- kind: ServiceAccount
  name: salesforce-admin
  namespace: salesforce-logs
roleRef:
  kind: Role
  name: salesforce-admin-role
  apiGroup: rbac.authorization.k8s.io
```

### ClusterRole for Cross-Namespace Operations

```yaml
# security/rbac/cluster-rbac.yaml
---
# Limited cluster role for metrics collection
apiVersion: rbac.authorization.k8s.io/v1
kind: ClusterRole
metadata:
  name: salesforce-metrics-reader
  labels:
    app.kubernetes.io/name: salesforce-metrics
    app.kubernetes.io/component: rbac
rules:
# Node metrics for infrastructure monitoring
- apiGroups: [""]
  resources: ["nodes", "nodes/metrics", "nodes/stats"]
  verbs: ["get", "list"]

# Pod metrics across the cluster (for infrastructure monitoring)
- apiGroups: [""]
  resources: ["pods"]
  verbs: ["get", "list"]
  # Restrict to specific namespaces if needed
  
# Metrics API access
- apiGroups: ["metrics.k8s.io"]
  resources: ["nodes", "pods"]
  verbs: ["get", "list"]

---
apiVersion: rbac.authorization.k8s.io/v1
kind: ClusterRoleBinding
metadata:
  name: salesforce-metrics-reader-binding
subjects:
- kind: ServiceAccount
  name: salesforce-monitoring
  namespace: salesforce-logs
roleRef:
  kind: ClusterRole
  name: salesforce-metrics-reader
  apiGroup: rbac.authorization.k8s.io
```

## 2. Pod Security Standards

### Pod Security Policy (Deprecated but still in use)

```yaml
# security/pod-security-policies/salesforce-psp.yaml
---
apiVersion: policy/v1beta1
kind: PodSecurityPolicy
metadata:
  name: salesforce-restricted-psp
  labels:
    app.kubernetes.io/name: salesforce-collector
    app.kubernetes.io/component: security
spec:
  # Privilege escalation
  privileged: false
  allowPrivilegeEscalation: false
  
  # Required security context
  requiredDropCapabilities:
    - ALL
  
  # Volume types
  allowedVolumeTypes:
    - 'configMap'
    - 'emptyDir'
    - 'projected'
    - 'secret'
    - 'downwardAPI'
    - 'persistentVolumeClaim'
  
  # Host network
  hostNetwork: false
  hostIPC: false
  hostPID: false
  
  # User restrictions
  runAsUser:
    rule: 'MustRunAsNonRoot'
  runAsGroup:
    rule: 'MustRunAs'
    ranges:
      - min: 1
        max: 65535
  
  # Filesystem
  fsGroup:
    rule: 'MustRunAs'
    ranges:
      - min: 1
        max: 65535
  readOnlyRootFilesystem: true
  
  # SELinux
  seLinux:
    rule: 'RunAsAny'
  
  # Forbidden sysctls
  forbiddenSysctls:
    - '*'
  
  # Host ports
  hostPorts:
    - min: 0
      max: 0

---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: salesforce-psp-user
  namespace: salesforce-logs
rules:
- apiGroups: ['policy']
  resources: ['podsecuritypolicies']
  verbs: ['use']
  resourceNames: ['salesforce-restricted-psp']

---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: salesforce-psp-binding
  namespace: salesforce-logs
roleRef:
  kind: Role
  name: salesforce-psp-user
  apiGroup: rbac.authorization.k8s.io
subjects:
- kind: ServiceAccount
  name: salesforce-collector
  namespace: salesforce-logs
- kind: ServiceAccount
  name: salesforce-monitoring
  namespace: salesforce-logs
```

### Pod Security Standards (Recommended)

```yaml
# security/pod-security-standards/namespace-security.yaml
---
apiVersion: v1
kind: Namespace
metadata:
  name: salesforce-logs
  labels:
    # Pod Security Standards labels
    pod-security.kubernetes.io/enforce: restricted
    pod-security.kubernetes.io/audit: restricted
    pod-security.kubernetes.io/warn: restricted
    
    # Additional security labels
    security.policy/network-isolation: enabled
    security.policy/monitoring: enabled
    app.kubernetes.io/name: salesforce-logs
    app.kubernetes.io/managed-by: helm
```

## 3. Network Policies

### Comprehensive Network Security

```yaml
# security/network-policies/collector-network-policy.yaml
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: salesforce-collector-netpol
  namespace: salesforce-logs
  labels:
    app.kubernetes.io/name: salesforce-collector
    app.kubernetes.io/component: security
spec:
  podSelector:
    matchLabels:
      app: salesforce-collector
  
  policyTypes:
  - Ingress
  - Egress
  
  # Ingress rules - very restrictive
  ingress:
  # Allow Prometheus to scrape metrics
  - from:
    - namespaceSelector:
        matchLabels:
          name: monitoring
    - podSelector:
        matchLabels:
          app: prometheus
    ports:
    - protocol: TCP
      port: 8080  # Metrics port
  
  # Allow health checks from within namespace
  - from:
    - namespaceSelector:
        matchLabels:
          name: salesforce-logs
    ports:
    - protocol: TCP
      port: 8090  # Health check port
  
  # Egress rules
  egress:
  # Allow HTTPS to Salesforce API
  - to: []
    ports:
    - protocol: TCP
      port: 443
    - protocol: TCP
      port: 53  # DNS
    - protocol: UDP
      port: 53  # DNS
  
  # Allow connection to PostgreSQL
  - to:
    - podSelector:
        matchLabels:
          app: postgresql
    ports:
    - protocol: TCP
      port: 5432
  
  # Allow connection to Kubernetes API (for ConfigMaps, etc.)
  - to:
    - namespaceSelector:
        matchLabels:
          name: kube-system
    ports:
    - protocol: TCP
      port: 443

---
# Database network policy
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: postgresql-netpol
  namespace: salesforce-logs
  labels:
    app.kubernetes.io/name: postgresql
    app.kubernetes.io/component: security
spec:
  podSelector:
    matchLabels:
      app: postgresql
  
  policyTypes:
  - Ingress
  - Egress
  
  ingress:
  # Allow connections from collector
  - from:
    - podSelector:
        matchLabels:
          app: salesforce-collector
    ports:
    - protocol: TCP
      port: 5432
  
  # Allow connections from Grafana
  - from:
    - podSelector:
        matchLabels:
          app: grafana
    ports:
    - protocol: TCP
      port: 5432
  
  # Allow monitoring
  - from:
    - podSelector:
        matchLabels:
          app: postgres-exporter
    ports:
    - protocol: TCP
      port: 5432
  
  egress:
  # Allow DNS resolution
  - to: []
    ports:
    - protocol: TCP
      port: 53
    - protocol: UDP
      port: 53
  
  # Allow NTP for time synchronization
  - to: []
    ports:
    - protocol: UDP
      port: 123

---
# Monitoring network policy
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: monitoring-netpol
  namespace: salesforce-logs
  labels:
    app.kubernetes.io/name: monitoring
    app.kubernetes.io/component: security
spec:
  podSelector:
    matchLabels:
      app.kubernetes.io/component: monitoring
  
  policyTypes:
  - Ingress
  - Egress
  
  ingress:
  # Allow external access to Grafana (through ingress)
  - from:
    - namespaceSelector:
        matchLabels:
          name: ingress-nginx
    ports:
    - protocol: TCP
      port: 3000
  
  # Allow Prometheus to access exporters
  - from:
    - podSelector:
        matchLabels:
          app: prometheus
    ports:
    - protocol: TCP
      port: 8080  # Application metrics
    - protocol: TCP
      port: 8081  # Custom metrics
  
  egress:
  # Allow access to all pods for metrics collection
  - to:
    - namespaceSelector:
        matchLabels:
          name: salesforce-logs
    ports:
    - protocol: TCP
      port: 8080
    - protocol: TCP
      port: 8081
  
  # Allow database access for Grafana
  - to:
    - podSelector:
        matchLabels:
          app: postgresql
    ports:
    - protocol: TCP
      port: 5432
  
  # Allow DNS
  - to: []
    ports:
    - protocol: TCP
      port: 53
    - protocol: UDP
      port: 53

---
# Default deny all policy (apply with caution)
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: default-deny-all
  namespace: salesforce-logs
  labels:
    app.kubernetes.io/component: security
spec:
  podSelector: {}
  policyTypes:
  - Ingress
  - Egress
  # No rules = deny all
```

## 4. Secrets Management

### External Secrets Operator Configuration

```yaml
# security/secrets/external-secrets-config.yaml
---
apiVersion: external-secrets.io/v1beta1
kind: SecretStore
metadata:
  name: vault-backend
  namespace: salesforce-logs
spec:
  provider:
    vault:
      server: "https://vault.example.com"
      path: "secret"
      version: "v2"
      auth:
        kubernetes:
          mountPath: "kubernetes"
          role: "salesforce-collector"
          serviceAccountRef:
            name: "salesforce-collector"

---
apiVersion: external-secrets.io/v1beta1
kind: ExternalSecret
metadata:
  name: salesforce-credentials
  namespace: salesforce-logs
spec:
  refreshInterval: 1h
  secretStoreRef:
    name: vault-backend
    kind: SecretStore
  target:
    name: salesforce-credentials
    creationPolicy: Owner
    template:
      type: Opaque
  data:
  - secretKey: username
    remoteRef:
      key: salesforce/production
      property: username
  - secretKey: password
    remoteRef:
      key: salesforce/production
      property: password
  - secretKey: security_token
    remoteRef:
      key: salesforce/production
      property: security_token
  - secretKey: client_id
    remoteRef:
      key: salesforce/production
      property: client_id
  - secretKey: client_secret
    remoteRef:
      key: salesforce/production
      property: client_secret

---
apiVersion: external-secrets.io/v1beta1
kind: ExternalSecret
metadata:
  name: database-credentials
  namespace: salesforce-logs
spec:
  refreshInterval: 6h
  secretStoreRef:
    name: vault-backend
    kind: SecretStore
  target:
    name: database-credentials
    creationPolicy: Owner
  data:
  - secretKey: username
    remoteRef:
      key: database/salesforce-logs
      property: username
  - secretKey: password
    remoteRef:
      key: database/salesforce-logs
      property: password
```

### Manual Secrets (for environments without external secret management)

```yaml
# security/secrets/manual-secrets.yaml
---
apiVersion: v1
kind: Secret
metadata:
  name: salesforce-credentials
  namespace: salesforce-logs
  labels:
    app.kubernetes.io/name: salesforce-collector
    app.kubernetes.io/component: security
type: Opaque
stringData:
  username: ""  # Fill in during deployment
  password: ""
  security_token: ""
  client_id: ""
  client_secret: ""

---
apiVersion: v1
kind: Secret
metadata:
  name: database-credentials
  namespace: salesforce-logs
  labels:
    app.kubernetes.io/name: postgresql
    app.kubernetes.io/component: security
type: Opaque
stringData:
  username: ""  # Fill in during deployment
  password: ""
  replication_username: ""
  replication_password: ""

---
apiVersion: v1
kind: Secret
metadata:
  name: grafana-credentials
  namespace: salesforce-logs
  labels:
    app.kubernetes.io/name: grafana
    app.kubernetes.io/component: security
type: Opaque
stringData:
  admin-password: ""  # Generate secure password
  secret-key: ""      # Generate random key for sessions
```

## 5. Security Contexts

### Application Security Context

```yaml
# security/security-contexts/collector-security-context.yaml
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: salesforce-collector
  namespace: salesforce-logs
spec:
  template:
    spec:
      # Pod-level security context
      securityContext:
        runAsNonRoot: true
        runAsUser: 1001
        runAsGroup: 1001
        fsGroup: 1001
        fsGroupChangePolicy: "OnRootMismatch"
        seccompProfile:
          type: RuntimeDefault
        supplementalGroups: []
      
      containers:
      - name: collector
        image: salesforce-collector:v1.0.0
        # Container-level security context
        securityContext:
          allowPrivilegeEscalation: false
          runAsNonRoot: true
          runAsUser: 1001
          runAsGroup: 1001
          readOnlyRootFilesystem: true
          capabilities:
            drop:
            - ALL
          seccompProfile:
            type: RuntimeDefault
        
        volumeMounts:
        # Writable tmp directory
        - name: tmp
          mountPath: /tmp
        - name: app-tmp
          mountPath: /app/tmp
        
        resources:
          requests:
            memory: "256Mi"
            cpu: "100m"
          limits:
            memory: "1Gi"
            cpu: "500m"
      
      volumes:
      - name: tmp
        emptyDir: {}
      - name: app-tmp
        emptyDir: {}
```

## 6. Admission Controllers & Policy Enforcement

### OPA Gatekeeper Policies

```yaml
# security/policies/gatekeeper-policies.yaml
---
# Require security context
apiVersion: templates.gatekeeper.sh/v1beta1
kind: ConstraintTemplate
metadata:
  name: requiresecuritycontext
spec:
  crd:
    spec:
      names:
        kind: RequireSecurityContext
      validation:
        properties:
          runAsNonRoot:
            type: boolean
          readOnlyRootFilesystem:
            type: boolean
  targets:
    - target: admission.k8s.gatekeeper.sh
      rego: |
        package requiresecuritycontext
        
        violation[{"msg": msg}] {
          container := input.review.object.spec.containers[_]
          not container.securityContext.runAsNonRoot == true
          msg := "Container must run as non-root user"
        }
        
        violation[{"msg": msg}] {
          container := input.review.object.spec.containers[_]
          not container.securityContext.readOnlyRootFilesystem == true
          msg := "Container must have read-only root filesystem"
        }

---
apiVersion: constraints.gatekeeper.sh/v1beta1
kind: RequireSecurityContext
metadata:
  name: must-have-security-context
spec:
  match:
    kinds:
      - apiGroups: ["apps"]
        kinds: ["Deployment", "StatefulSet", "DaemonSet"]
    namespaces: ["salesforce-logs"]
  parameters:
    runAsNonRoot: true
    readOnlyRootFilesystem: true

---
# Require resource limits
apiVersion: templates.gatekeeper.sh/v1beta1
kind: ConstraintTemplate
metadata:
  name: requireresources
spec:
  crd:
    spec:
      names:
        kind: RequireResources
      validation:
        properties:
          limits:
            type: array
            items:
              type: string
          requests:
            type: array
            items:
              type: string
  targets:
    - target: admission.k8s.gatekeeper.sh
      rego: |
        package requireresources
        
        violation[{"msg": msg}] {
          container := input.review.object.spec.containers[_]
          required := input.parameters.limits
          provided := container.resources.limits
          missing := required[_]
          not provided[missing]
          msg := sprintf("Container <%v> is missing required resource limit <%v>", [container.name, missing])
        }

---
apiVersion: constraints.gatekeeper.sh/v1beta1
kind: RequireResources
metadata:
  name: must-have-resource-limits
spec:
  match:
    kinds:
      - apiGroups: ["apps"]
        kinds: ["Deployment", "StatefulSet"]
    namespaces: ["salesforce-logs"]
  parameters:
    limits: ["memory", "cpu"]
    requests: ["memory", "cpu"]
```

## 7. TLS and Encryption

### TLS Configuration

```yaml
# security/certificates/tls-config.yaml
---
# Certificate Issuer
apiVersion: cert-manager.io/v1
kind: Issuer
metadata:
  name: letsencrypt-prod
  namespace: salesforce-logs
spec:
  acme:
    server: https://acme-v02.api.letsencrypt.org/directory
    email: admin@example.com
    privateKeySecretRef:
      name: letsencrypt-prod
    solvers:
    - http01:
        ingress:
          class: nginx

---
# TLS Certificate for Grafana
apiVersion: cert-manager.io/v1
kind: Certificate
metadata:
  name: grafana-tls
  namespace: salesforce-logs
spec:
  secretName: grafana-tls-secret
  issuerRef:
    name: letsencrypt-prod
    kind: Issuer
  dnsNames:
  - grafana.salesforce-logs.example.com

---
# Ingress with TLS
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: grafana-ingress
  namespace: salesforce-logs
  annotations:
    kubernetes.io/ingress.class: nginx
    cert-manager.io/issuer: letsencrypt-prod
    nginx.ingress.kubernetes.io/ssl-redirect: "true"
    nginx.ingress.kubernetes.io/force-ssl-redirect: "true"
    nginx.ingress.kubernetes.io/proxy-body-size: "64m"
    # Security headers
    nginx.ingress.kubernetes.io/server-snippet: |
      add_header X-Frame-Options "SAMEORIGIN" always;
      add_header X-Content-Type-Options "nosniff" always;
      add_header X-XSS-Protection "1; mode=block" always;
      add_header Referrer-Policy "no-referrer-when-downgrade" always;
      add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
spec:
  tls:
  - hosts:
    - grafana.salesforce-logs.example.com
    secretName: grafana-tls-secret
  rules:
  - host: grafana.salesforce-logs.example.com
    http:
      paths:
      - path: /
        pathType: Prefix
        backend:
          service:
            name: grafana
            port:
              number: 3000
```

## 8. Security Monitoring and Audit

### Security Event Monitoring

```yaml
# security/monitoring/security-monitoring.yaml
---
apiVersion: v1
kind: ConfigMap
metadata:
  name: security-rules
  namespace: salesforce-logs
data:
  security-rules.yml: |
    groups:
    - name: security-alerts
      rules:
      
      # Pod security violations
      - alert: PodSecurityViolation
        expr: increase(gatekeeper_violations_total[5m]) > 0
        for: 0m
        labels:
          severity: warning
          category: security
        annotations:
          summary: "Pod security policy violation detected"
          description: "{{ $value }} security policy violations in the last 5 minutes"
      
      # Failed authentication attempts
      - alert: KubernetesUnauthorizedAccess
        expr: increase(apiserver_audit_requests_total{verb="create",objectRef_resource="tokenreviews",response_code!~"2.."}[5m]) > 10
        for: 2m
        labels:
          severity: critical
          category: security
        annotations:
          summary: "High number of unauthorized API requests"
          description: "{{ $value }} unauthorized requests to Kubernetes API"
      
      # Privilege escalation attempts
      - alert: PrivilegeEscalation
        expr: increase(apiserver_audit_requests_total{verb="create",objectRef_resource="pods",objectRef_subresource="exec"}[5m]) > 5
        for: 1m
        labels:
          severity: critical
          category: security
        annotations:
          summary: "Potential privilege escalation detected"
          description: "{{ $value }} pod exec requests in the last 5 minutes"
      
      # Secret access monitoring
      - alert: SecretAccess
        expr: increase(apiserver_audit_requests_total{objectRef_resource="secrets",verb=~"get|list"}[10m]) > 20
        for: 5m
        labels:
          severity: warning
          category: security
        annotations:
          summary: "High secret access rate"
          description: "{{ $value }} secret access requests in the last 10 minutes"
```

## 9. Compliance and Audit Logging

### Kubernetes Audit Policy

```yaml
# security/audit/audit-policy.yaml
---
apiVersion: audit.k8s.io/v1
kind: Policy
rules:
# Log security-sensitive resources
- level: Request
  resources:
  - group: ""
    resources: ["secrets", "serviceaccounts"]
  - group: "rbac.authorization.k8s.io"
    resources: ["*"]
  
# Log all modifications in salesforce-logs namespace
- level: Request
  namespaces: ["salesforce-logs"]
  verbs: ["create", "update", "patch", "delete"]
  
# Log exec/portforward attempts
- level: Request
  resources:
  - group: ""
    resources: ["pods/exec", "pods/portforward", "pods/proxy"]
  
# Log high-privilege operations
- level: Request
  userGroups: ["system:masters"]
  
# Don't log routine operations
- level: None
  resources:
  - group: ""
    resources: ["events", "nodes/status", "pods/status"]
  verbs: ["get", "list", "watch"]
```

This comprehensive security setup provides:

1. **Defense in Depth**: Multiple security layers from network to application level
2. **Least Privilege Access**: RBAC with minimal required permissions
3. **Network Isolation**: Fine-grained network policies
4. **Secrets Management**: Secure handling of sensitive data
5. **Runtime Security**: Pod security standards and admission control
6. **Monitoring & Audit**: Comprehensive security monitoring and compliance logging
7. **Compliance Ready**: Meets enterprise security requirements

The security configuration follows industry best practices and provides a strong foundation for running the Salesforce logs collection system securely in production.