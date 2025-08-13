# CI/CD Pipeline Configuration

## Overview

This CI/CD setup provides multiple pipeline options for different platforms, following DevOps best practices with security scanning, automated testing, and progressive deployment strategies.

```mermaid
graph LR
    subgraph "Source Control"
        GIT[Git Repository]
        PR[Pull Request]
        MAIN[Main Branch]
    end
    
    subgraph "CI Pipeline"
        BUILD[Build & Test]
        SCAN[Security Scan]
        IMAGE[Build Image]
        PUSH[Push to Registry]
    end
    
    subgraph "CD Pipeline"
        DEV[Deploy to Dev]
        STAGING[Deploy to Staging]
        PROD[Deploy to Production]
    end
    
    subgraph "Quality Gates"
        UNIT[Unit Tests]
        INTEGRATION[Integration Tests]
        SECURITY[Security Tests]
        SMOKE[Smoke Tests]
    end
    
    GIT --> BUILD
    PR --> BUILD
    BUILD --> UNIT
    UNIT --> INTEGRATION
    INTEGRATION --> SECURITY
    SECURITY --> SCAN
    SCAN --> IMAGE
    IMAGE --> PUSH
    PUSH --> DEV
    DEV --> SMOKE
    SMOKE --> STAGING
    STAGING --> PROD
    MAIN --> PROD
```

## 1. GitHub Actions Workflow

### Main CI/CD Workflow

```yaml
# .github/workflows/ci-cd.yml
name: CI/CD Pipeline

on:
  push:
    branches: [main, develop]
    tags: ['v*']
  pull_request:
    branches: [main, develop]

env:
  REGISTRY: ghcr.io
  IMAGE_NAME: ${{ github.repository }}/salesforce-collector
  HELM_CHART_PATH: ./helm/salesforce-logs

jobs:
  # =====================================================
  # CI Jobs (Run on all pushes and PRs)
  # =====================================================
  
  code-quality:
    name: Code Quality & Security
    runs-on: ubuntu-latest
    steps:
    - name: Checkout code
      uses: actions/checkout@v4
      with:
        fetch-depth: 0  # Needed for SonarCloud
    
    - name: Set up Python
      uses: actions/setup-python@v4
      with:
        python-version: '3.11'
    
    - name: Install dependencies
      run: |
        python -m pip install --upgrade pip
        pip install -r apps/collector/requirements.txt
        pip install -r apps/collector/requirements-dev.txt
    
    - name: Run code formatting check
      run: |
        black --check apps/collector/src/
        isort --check-only apps/collector/src/
    
    - name: Run linting
      run: |
        flake8 apps/collector/src/
        pylint apps/collector/src/
    
    - name: Run type checking
      run: mypy apps/collector/src/
    
    - name: Run security scanning
      run: |
        bandit -r apps/collector/src/
        safety check -r apps/collector/requirements.txt
    
    - name: SonarCloud Scan
      uses: SonarSource/sonarcloud-github-action@master
      env:
        GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
        SONAR_TOKEN: ${{ secrets.SONAR_TOKEN }}

  unit-tests:
    name: Unit Tests
    runs-on: ubuntu-latest
    services:
      postgres:
        image: postgres:15-alpine
        env:
          POSTGRES_PASSWORD: postgres
          POSTGRES_DB: test_db
        options: >-
          --health-cmd pg_isready
          --health-interval 10s
          --health-timeout 5s
          --health-retries 5
        ports:
          - 5432:5432
    
    steps:
    - name: Checkout code
      uses: actions/checkout@v4
    
    - name: Set up Python
      uses: actions/setup-python@v4
      with:
        python-version: '3.11'
    
    - name: Install dependencies
      run: |
        python -m pip install --upgrade pip
        pip install -r apps/collector/requirements.txt
        pip install -r apps/collector/requirements-dev.txt
    
    - name: Run unit tests
      env:
        DB_HOST: localhost
        DB_PORT: 5432
        DB_NAME: test_db
        DB_USERNAME: postgres
        DB_PASSWORD: postgres
      run: |
        cd apps/collector
        pytest tests/ \
          --cov=src/ \
          --cov-report=xml \
          --cov-report=html \
          --junit-xml=pytest-results.xml \
          -v
    
    - name: Upload coverage reports
      uses: codecov/codecov-action@v3
      with:
        file: ./apps/collector/coverage.xml
        flags: unittests
        name: codecov-umbrella
    
    - name: Upload test results
      uses: actions/upload-artifact@v3
      if: always()
      with:
        name: pytest-results
        path: apps/collector/pytest-results.xml

  build-and-push:
    name: Build and Push Docker Image
    runs-on: ubuntu-latest
    needs: [code-quality, unit-tests]
    if: github.event_name == 'push'
    outputs:
      image: ${{ steps.image.outputs.image }}
      digest: ${{ steps.build.outputs.digest }}
    
    steps:
    - name: Checkout code
      uses: actions/checkout@v4
    
    - name: Set up Docker Buildx
      uses: docker/setup-buildx-action@v3
    
    - name: Log in to Container Registry
      uses: docker/login-action@v3
      with:
        registry: ${{ env.REGISTRY }}
        username: ${{ github.actor }}
        password: ${{ secrets.GITHUB_TOKEN }}
    
    - name: Extract metadata
      id: meta
      uses: docker/metadata-action@v5
      with:
        images: ${{ env.REGISTRY }}/${{ env.IMAGE_NAME }}
        tags: |
          type=ref,event=branch
          type=ref,event=pr
          type=semver,pattern={{version}}
          type=semver,pattern={{major}}.{{minor}}
          type=sha,prefix={{branch}}-
    
    - name: Build and push Docker image
      id: build
      uses: docker/build-push-action@v5
      with:
        context: ./apps/collector
        push: true
        tags: ${{ steps.meta.outputs.tags }}
        labels: ${{ steps.meta.outputs.labels }}
        cache-from: type=gha
        cache-to: type=gha,mode=max
        platforms: linux/amd64,linux/arm64
    
    - name: Output image
      id: image
      run: echo "image=${{ env.REGISTRY }}/${{ env.IMAGE_NAME }}:${{ github.sha }}" >> $GITHUB_OUTPUT

  helm-lint:
    name: Helm Chart Validation
    runs-on: ubuntu-latest
    steps:
    - name: Checkout code
      uses: actions/checkout@v4
    
    - name: Set up Helm
      uses: azure/setup-helm@v3
      with:
        version: '3.12.0'
    
    - name: Helm lint
      run: helm lint ${{ env.HELM_CHART_PATH }}
    
    - name: Helm template
      run: |
        helm template test-release ${{ env.HELM_CHART_PATH }} \
          --values ${{ env.HELM_CHART_PATH }}/values-dev.yaml \
          --debug > /tmp/rendered-templates.yaml
    
    - name: Validate Kubernetes manifests
      uses: instrumenta/kubeval-action@master
      with:
        files: /tmp/rendered-templates.yaml

  # =====================================================
  # Security Scanning
  # =====================================================
  
  container-security-scan:
    name: Container Security Scan
    runs-on: ubuntu-latest
    needs: [build-and-push]
    if: github.event_name == 'push'
    
    steps:
    - name: Run Trivy vulnerability scanner
      uses: aquasecurity/trivy-action@master
      with:
        image-ref: ${{ needs.build-and-push.outputs.image }}
        format: 'sarif'
        output: 'trivy-results.sarif'
    
    - name: Upload Trivy scan results to GitHub Security tab
      uses: github/codeql-action/upload-sarif@v2
      if: always()
      with:
        sarif_file: 'trivy-results.sarif'

  # =====================================================
  # CD Jobs (Deploy to different environments)
  # =====================================================
  
  deploy-dev:
    name: Deploy to Development
    runs-on: ubuntu-latest
    needs: [build-and-push, helm-lint]
    if: github.ref == 'refs/heads/develop' && github.event_name == 'push'
    environment:
      name: development
      url: https://grafana-dev.salesforce-logs.example.com
    
    steps:
    - name: Checkout code
      uses: actions/checkout@v4
    
    - name: Set up Helm
      uses: azure/setup-helm@v3
      with:
        version: '3.12.0'
    
    - name: Configure kubectl
      uses: azure/k8s-set-context@v3
      with:
        method: kubeconfig
        kubeconfig: ${{ secrets.KUBE_CONFIG_DEV }}
    
    - name: Deploy to Development
      run: |
        helm upgrade --install salesforce-logs-dev ${{ env.HELM_CHART_PATH }} \
          --namespace salesforce-logs-dev \
          --create-namespace \
          --values ${{ env.HELM_CHART_PATH }}/values-dev.yaml \
          --set collector.image.tag=${{ github.sha }} \
          --set collector.image.repository=${{ env.REGISTRY }}/${{ env.IMAGE_NAME }} \
          --wait \
          --timeout=600s
    
    - name: Run smoke tests
      run: |
        kubectl wait --for=condition=ready pod \
          -l app=salesforce-collector \
          -n salesforce-logs-dev \
          --timeout=300s
        
        # Basic health check
        kubectl exec -n salesforce-logs-dev \
          deployment/salesforce-collector -- \
          curl -f http://localhost:8090/health || exit 1

  deploy-staging:
    name: Deploy to Staging
    runs-on: ubuntu-latest
    needs: [deploy-dev, container-security-scan]
    if: github.ref == 'refs/heads/main' && github.event_name == 'push'
    environment:
      name: staging
      url: https://grafana-staging.salesforce-logs.example.com
    
    steps:
    - name: Checkout code
      uses: actions/checkout@v4
    
    - name: Set up Helm
      uses: azure/setup-helm@v3
      with:
        version: '3.12.0'
    
    - name: Configure kubectl
      uses: azure/k8s-set-context@v3
      with:
        method: kubeconfig
        kubeconfig: ${{ secrets.KUBE_CONFIG_STAGING }}
    
    - name: Deploy to Staging
      run: |
        helm upgrade --install salesforce-logs-staging ${{ env.HELM_CHART_PATH }} \
          --namespace salesforce-logs-staging \
          --create-namespace \
          --values ${{ env.HELM_CHART_PATH }}/values-staging.yaml \
          --set collector.image.tag=${{ github.sha }} \
          --set collector.image.repository=${{ env.REGISTRY }}/${{ env.IMAGE_NAME }} \
          --wait \
          --timeout=600s
    
    - name: Run integration tests
      run: |
        kubectl wait --for=condition=ready pod \
          -l app=salesforce-collector \
          -n salesforce-logs-staging \
          --timeout=300s
        
        # Run comprehensive tests
        cd tests/integration
        python -m pytest test_full_pipeline.py -v

  deploy-production:
    name: Deploy to Production
    runs-on: ubuntu-latest
    needs: [deploy-staging]
    if: startsWith(github.ref, 'refs/tags/v')
    environment:
      name: production
      url: https://grafana.salesforce-logs.example.com
    
    steps:
    - name: Checkout code
      uses: actions/checkout@v4
    
    - name: Set up Helm
      uses: azure/setup-helm@v3
      with:
        version: '3.12.0'
    
    - name: Configure kubectl
      uses: azure/k8s-set-context@v3
      with:
        method: kubeconfig
        kubeconfig: ${{ secrets.KUBE_CONFIG_PROD }}
    
    - name: Deploy to Production
      run: |
        helm upgrade --install salesforce-logs ${{ env.HELM_CHART_PATH }} \
          --namespace salesforce-logs \
          --create-namespace \
          --values ${{ env.HELM_CHART_PATH }}/values-prod.yaml \
          --set collector.image.tag=${{ github.ref_name }} \
          --set collector.image.repository=${{ env.REGISTRY }}/${{ env.IMAGE_NAME }} \
          --wait \
          --timeout=600s
    
    - name: Post-deployment validation
      run: |
        kubectl wait --for=condition=ready pod \
          -l app=salesforce-collector \
          -n salesforce-logs \
          --timeout=300s
        
        # Validate all services are healthy
        kubectl get pods -n salesforce-logs
        kubectl get services -n salesforce-logs
        
        # Run production smoke tests
        cd tests/e2e
        python -m pytest test_production_health.py -v

  # =====================================================
  # Notification and Cleanup
  # =====================================================
  
  notify:
    name: Send Notifications
    runs-on: ubuntu-latest
    needs: [deploy-production]
    if: always()
    
    steps:
    - name: Notify Slack on Success
      if: needs.deploy-production.result == 'success'
      uses: 8398a7/action-slack@v3
      with:
        status: success
        text: "🚀 Successfully deployed Salesforce Collector ${{ github.ref_name }} to production!"
        webhook_url: ${{ secrets.SLACK_WEBHOOK }}
    
    - name: Notify Slack on Failure
      if: needs.deploy-production.result == 'failure'
      uses: 8398a7/action-slack@v3
      with:
        status: failure
        text: "❌ Failed to deploy Salesforce Collector ${{ github.ref_name }} to production!"
        webhook_url: ${{ secrets.SLACK_WEBHOOK }}
```

### Security Scanning Workflow

```yaml
# .github/workflows/security-scan.yml
name: Security Scanning

on:
  schedule:
    - cron: '0 2 * * 0'  # Weekly on Sunday at 2 AM
  workflow_dispatch:  # Manual trigger

jobs:
  dependency-scan:
    name: Dependency Vulnerability Scan
    runs-on: ubuntu-latest
    
    steps:
    - name: Checkout code
      uses: actions/checkout@v4
    
    - name: Set up Python
      uses: actions/setup-python@v4
      with:
        python-version: '3.11'
    
    - name: Install dependencies
      run: |
        python -m pip install --upgrade pip
        pip install safety pip-audit
    
    - name: Run Safety check
      run: safety check -r apps/collector/requirements.txt --json > safety-report.json
    
    - name: Run pip-audit
      run: pip-audit -r apps/collector/requirements.txt --format=json --output=pip-audit-report.json
    
    - name: Upload security reports
      uses: actions/upload-artifact@v3
      with:
        name: security-reports
        path: |
          safety-report.json
          pip-audit-report.json

  container-scan:
    name: Container Security Scan
    runs-on: ubuntu-latest
    
    steps:
    - name: Checkout code
      uses: actions/checkout@v4
    
    - name: Build image for scanning
      run: |
        docker build -t salesforce-collector:scan ./apps/collector
    
    - name: Run Trivy vulnerability scanner
      uses: aquasecurity/trivy-action@master
      with:
        image-ref: 'salesforce-collector:scan'
        format: 'json'
        output: 'trivy-report.json'
    
    - name: Run Grype vulnerability scanner
      uses: anchore/scan-action@v3
      with:
        image: 'salesforce-collector:scan'
        output-format: json
        output-file: grype-report.json
    
    - name: Upload scan results
      uses: actions/upload-artifact@v3
      with:
        name: container-security-reports
        path: |
          trivy-report.json
          grype-report.json

  secrets-scan:
    name: Secrets Scan
    runs-on: ubuntu-latest
    
    steps:
    - name: Checkout code
      uses: actions/checkout@v4
      with:
        fetch-depth: 0
    
    - name: Run TruffleHog
      uses: trufflesecurity/trufflehog@main
      with:
        path: ./
        base: main
        head: HEAD
        extra_args: --debug --only-verified
```

## 2. GitLab CI Configuration

```yaml
# .gitlab-ci.yml
stages:
  - validate
  - test
  - build
  - security
  - deploy-dev
  - deploy-staging
  - deploy-prod

variables:
  DOCKER_DRIVER: overlay2
  DOCKER_TLS_CERTDIR: "/certs"
  IMAGE_NAME: $CI_REGISTRY_IMAGE/salesforce-collector
  HELM_CHART_PATH: ./helm/salesforce-logs

# =====================================================
# Validation Stage
# =====================================================

code-quality:
  stage: validate
  image: python:3.11-slim
  before_script:
    - pip install -r apps/collector/requirements-dev.txt
  script:
    - black --check apps/collector/src/
    - isort --check-only apps/collector/src/
    - flake8 apps/collector/src/
    - pylint apps/collector/src/
    - mypy apps/collector/src/
    - bandit -r apps/collector/src/
  rules:
    - if: $CI_PIPELINE_SOURCE == "merge_request_event"
    - if: $CI_COMMIT_BRANCH == "main"
    - if: $CI_COMMIT_BRANCH == "develop"

helm-validation:
  stage: validate
  image: alpine/helm:3.12.0
  script:
    - helm lint $HELM_CHART_PATH
    - helm template test-release $HELM_CHART_PATH --values $HELM_CHART_PATH/values-dev.yaml
  rules:
    - if: $CI_PIPELINE_SOURCE == "merge_request_event"
    - if: $CI_COMMIT_BRANCH == "main"
    - if: $CI_COMMIT_BRANCH == "develop"

# =====================================================
# Test Stage
# =====================================================

unit-tests:
  stage: test
  image: python:3.11-slim
  services:
    - postgres:15-alpine
  variables:
    POSTGRES_DB: test_db
    POSTGRES_USER: postgres
    POSTGRES_PASSWORD: postgres
    DB_HOST: postgres
    DB_PORT: 5432
    DB_NAME: test_db
    DB_USERNAME: postgres
    DB_PASSWORD: postgres
  before_script:
    - pip install -r apps/collector/requirements.txt
    - pip install -r apps/collector/requirements-dev.txt
  script:
    - cd apps/collector
    - pytest tests/ --cov=src/ --cov-report=xml --junit-xml=pytest-results.xml -v
  coverage: '/TOTAL.*\s+(\d+%)$/'
  artifacts:
    reports:
      junit: apps/collector/pytest-results.xml
      coverage_report:
        coverage_format: cobertura
        path: apps/collector/coverage.xml
  rules:
    - if: $CI_PIPELINE_SOURCE == "merge_request_event"
    - if: $CI_COMMIT_BRANCH == "main"
    - if: $CI_COMMIT_BRANCH == "develop"

# =====================================================
# Build Stage
# =====================================================

build-image:
  stage: build
  image: docker:24-dind
  services:
    - docker:24-dind
  before_script:
    - echo $CI_REGISTRY_PASSWORD | docker login -u $CI_REGISTRY_USER --password-stdin $CI_REGISTRY
  script:
    - cd apps/collector
    - docker build -t $IMAGE_NAME:$CI_COMMIT_SHA .
    - docker tag $IMAGE_NAME:$CI_COMMIT_SHA $IMAGE_NAME:latest
    - docker push $IMAGE_NAME:$CI_COMMIT_SHA
    - docker push $IMAGE_NAME:latest
  rules:
    - if: $CI_COMMIT_BRANCH == "main"
    - if: $CI_COMMIT_BRANCH == "develop"
    - if: $CI_COMMIT_TAG

# =====================================================
# Security Stage
# =====================================================

container-security-scan:
  stage: security
  image: aquasec/trivy:latest
  script:
    - trivy image --format json --output trivy-report.json $IMAGE_NAME:$CI_COMMIT_SHA
    - trivy image --exit-code 1 --severity HIGH,CRITICAL $IMAGE_NAME:$CI_COMMIT_SHA
  artifacts:
    reports:
      container_scanning: trivy-report.json
  rules:
    - if: $CI_COMMIT_BRANCH == "main"
    - if: $CI_COMMIT_BRANCH == "develop"

# =====================================================
# Deployment Stages
# =====================================================

.deploy_template: &deploy_template
  image: alpine/helm:3.12.0
  before_script:
    - apk add --no-cache curl
    - curl -LO "https://dl.k8s.io/release/$(curl -L -s https://dl.k8s.io/release/stable.txt)/bin/linux/amd64/kubectl"
    - chmod +x kubectl
    - mv kubectl /usr/local/bin/
    - mkdir -p ~/.kube
    - echo "$KUBE_CONFIG" | base64 -d > ~/.kube/config

deploy-dev:
  <<: *deploy_template
  stage: deploy-dev
  environment:
    name: development
    url: https://grafana-dev.salesforce-logs.example.com
  variables:
    KUBE_CONFIG: $KUBE_CONFIG_DEV
  script:
    - |
      helm upgrade --install salesforce-logs-dev $HELM_CHART_PATH \
        --namespace salesforce-logs-dev \
        --create-namespace \
        --values $HELM_CHART_PATH/values-dev.yaml \
        --set collector.image.tag=$CI_COMMIT_SHA \
        --set collector.image.repository=$IMAGE_NAME \
        --wait --timeout=600s
    - kubectl wait --for=condition=ready pod -l app=salesforce-collector -n salesforce-logs-dev --timeout=300s
  rules:
    - if: $CI_COMMIT_BRANCH == "develop"

deploy-staging:
  <<: *deploy_template
  stage: deploy-staging
  environment:
    name: staging
    url: https://grafana-staging.salesforce-logs.example.com
  variables:
    KUBE_CONFIG: $KUBE_CONFIG_STAGING
  script:
    - |
      helm upgrade --install salesforce-logs-staging $HELM_CHART_PATH \
        --namespace salesforce-logs-staging \
        --create-namespace \
        --values $HELM_CHART_PATH/values-staging.yaml \
        --set collector.image.tag=$CI_COMMIT_SHA \
        --set collector.image.repository=$IMAGE_NAME \
        --wait --timeout=600s
    - kubectl wait --for=condition=ready pod -l app=salesforce-collector -n salesforce-logs-staging --timeout=300s
  rules:
    - if: $CI_COMMIT_BRANCH == "main"

deploy-prod:
  <<: *deploy_template
  stage: deploy-prod
  environment:
    name: production
    url: https://grafana.salesforce-logs.example.com
  variables:
    KUBE_CONFIG: $KUBE_CONFIG_PROD
  script:
    - |
      helm upgrade --install salesforce-logs $HELM_CHART_PATH \
        --namespace salesforce-logs \
        --create-namespace \
        --values $HELM_CHART_PATH/values-prod.yaml \
        --set collector.image.tag=$CI_COMMIT_TAG \
        --set collector.image.repository=$IMAGE_NAME \
        --wait --timeout=600s
    - kubectl wait --for=condition=ready pod -l app=salesforce-collector -n salesforce-logs --timeout=300s
  rules:
    - if: $CI_COMMIT_TAG
  when: manual
```

## 3. Jenkins Pipeline

```groovy
// ci-cd/jenkins/Jenkinsfile
pipeline {
    agent any
    
    environment {
        REGISTRY = 'ghcr.io'
        IMAGE_NAME = 'your-org/salesforce-collector'
        HELM_CHART_PATH = './helm/salesforce-logs'
        SONAR_PROJECT_KEY = 'salesforce-collector'
    }
    
    options {
        buildDiscarder(logRotator(numToKeepStr: '10'))
        timeout(time: 60, unit: 'MINUTES')
        timestamps()
    }
    
    stages {
        stage('Checkout') {
            steps {
                checkout scm
                script {
                    env.GIT_COMMIT_SHORT = sh(
                        script: 'git rev-parse --short HEAD',
                        returnStdout: true
                    ).trim()
                }
            }
        }
        
        stage('Code Quality') {
            parallel {
                stage('Python Linting') {
                    steps {
                        sh '''
                            cd apps/collector
                            python -m venv venv
                            source venv/bin/activate
                            pip install -r requirements-dev.txt
                            black --check src/
                            isort --check-only src/
                            flake8 src/
                            pylint src/
                            mypy src/
                        '''
                    }
                }
                
                stage('Security Scan') {
                    steps {
                        sh '''
                            cd apps/collector
                            source venv/bin/activate
                            bandit -r src/ -f json -o bandit-report.json || true
                            safety check -r requirements.txt --json --output safety-report.json || true
                        '''
                        archiveArtifacts artifacts: 'apps/collector/*-report.json', allowEmptyArchive: true
                    }
                }
                
                stage('Helm Lint') {
                    steps {
                        sh '''
                            helm lint ${HELM_CHART_PATH}
                            helm template test-release ${HELM_CHART_PATH} \
                                --values ${HELM_CHART_PATH}/values-dev.yaml \
                                --dry-run > /tmp/rendered-templates.yaml
                        '''
                    }
                }
            }
        }
        
        stage('Tests') {
            steps {
                sh '''
                    cd apps/collector
                    source venv/bin/activate
                    pip install -r requirements.txt
                    
                    # Start test database
                    docker run -d --name test-postgres \
                        -e POSTGRES_PASSWORD=postgres \
                        -e POSTGRES_DB=test_db \
                        -p 5432:5432 postgres:15-alpine
                    
                    # Wait for database
                    sleep 10
                    
                    # Run tests
                    export DB_HOST=localhost
                    export DB_PORT=5432
                    export DB_NAME=test_db
                    export DB_USERNAME=postgres
                    export DB_PASSWORD=postgres
                    
                    pytest tests/ \
                        --cov=src/ \
                        --cov-report=xml \
                        --junit-xml=pytest-results.xml \
                        -v
                '''
            }
            post {
                always {
                    sh 'docker rm -f test-postgres || true'
                    junit 'apps/collector/pytest-results.xml'
                    publishCoverage adapters: [
                        coberturaAdapter('apps/collector/coverage.xml')
                    ], sourceFileResolver: sourceFiles('STORE_LAST_BUILD')
                }
            }
        }
        
        stage('SonarQube Analysis') {
            when {
                anyOf {
                    branch 'main'
                    branch 'develop'
                    changeRequest()
                }
            }
            steps {
                withSonarQubeEnv('SonarQube') {
                    sh '''
                        sonar-scanner \
                            -Dsonar.projectKey=${SONAR_PROJECT_KEY} \
                            -Dsonar.sources=apps/collector/src \
                            -Dsonar.tests=apps/collector/tests \
                            -Dsonar.python.coverage.reportPaths=apps/collector/coverage.xml \
                            -Dsonar.python.xunit.reportPath=apps/collector/pytest-results.xml
                    '''
                }
                
                timeout(time: 10, unit: 'MINUTES') {
                    script {
                        def qg = waitForQualityGate()
                        if (qg.status != 'OK') {
                            error "Pipeline aborted due to quality gate failure: ${qg.status}"
                        }
                    }
                }
            }
        }
        
        stage('Build Image') {
            when {
                anyOf {
                    branch 'main'
                    branch 'develop'
                    tag pattern: 'v\\d+\\.\\d+\\.\\d+', comparator: 'REGEXP'
                }
            }
            steps {
                script {
                    def image = docker.build("${IMAGE_NAME}:${env.GIT_COMMIT_SHORT}", "./apps/collector")
                    
                    docker.withRegistry("https://${REGISTRY}", 'github-registry-credentials') {
                        image.push()
                        image.push("latest")
                        
                        if (env.TAG_NAME) {
                            image.push(env.TAG_NAME)
                        }
                    }
                }
            }
        }
        
        stage('Container Security Scan') {
            when {
                anyOf {
                    branch 'main'
                    branch 'develop'
                }
            }
            steps {
                sh '''
                    docker run --rm -v /var/run/docker.sock:/var/run/docker.sock \
                        -v $(pwd):/tmp/workspace \
                        aquasec/trivy:latest image \
                        --format json \
                        --output /tmp/workspace/trivy-report.json \
                        ${IMAGE_NAME}:${GIT_COMMIT_SHORT}
                '''
                archiveArtifacts artifacts: 'trivy-report.json', allowEmptyArchive: true
            }
        }
        
        stage('Deploy Development') {
            when {
                branch 'develop'
            }
            environment {
                KUBECONFIG = credentials('kubeconfig-dev')
            }
            steps {
                sh '''
                    helm upgrade --install salesforce-logs-dev ${HELM_CHART_PATH} \
                        --namespace salesforce-logs-dev \
                        --create-namespace \
                        --values ${HELM_CHART_PATH}/values-dev.yaml \
                        --set collector.image.tag=${GIT_COMMIT_SHORT} \
                        --set collector.image.repository=${REGISTRY}/${IMAGE_NAME} \
                        --wait --timeout=600s
                    
                    kubectl wait --for=condition=ready pod \
                        -l app=salesforce-collector \
                        -n salesforce-logs-dev \
                        --timeout=300s
                '''
            }
        }
        
        stage('Deploy Staging') {
            when {
                branch 'main'
            }
            environment {
                KUBECONFIG = credentials('kubeconfig-staging')
            }
            steps {
                sh '''
                    helm upgrade --install salesforce-logs-staging ${HELM_CHART_PATH} \
                        --namespace salesforce-logs-staging \
                        --create-namespace \
                        --values ${HELM_CHART_PATH}/values-staging.yaml \
                        --set collector.image.tag=${GIT_COMMIT_SHORT} \
                        --set collector.image.repository=${REGISTRY}/${IMAGE_NAME} \
                        --wait --timeout=600s
                    
                    kubectl wait --for=condition=ready pod \
                        -l app=salesforce-collector \
                        -n salesforce-logs-staging \
                        --timeout=300s
                '''
            }
        }
        
        stage('Deploy Production') {
            when {
                tag pattern: 'v\\d+\\.\\d+\\.\\d+', comparator: 'REGEXP'
            }
            environment {
                KUBECONFIG = credentials('kubeconfig-prod')
            }
            input {
                message 'Deploy to production?'
                ok 'Deploy'
                submitterParameter 'APPROVER'
            }
            steps {
                sh '''
                    helm upgrade --install salesforce-logs ${HELM_CHART_PATH} \
                        --namespace salesforce-logs \
                        --create-namespace \
                        --values ${HELM_CHART_PATH}/values-prod.yaml \
                        --set collector.image.tag=${TAG_NAME} \
                        --set collector.image.repository=${REGISTRY}/${IMAGE_NAME} \
                        --wait --timeout=600s
                    
                    kubectl wait --for=condition=ready pod \
                        -l app=salesforce-collector \
                        -n salesforce-logs \
                        --timeout=300s
                '''
            }
        }
    }
    
    post {
        always {
            cleanWs()
        }
        success {
            script {
                if (env.BRANCH_NAME == 'main' || env.TAG_NAME) {
                    slackSend(
                        color: 'good',
                        message: "✅ Pipeline succeeded for ${env.JOB_NAME} - ${env.BUILD_NUMBER} (${env.GIT_COMMIT_SHORT})",
                        channel: '#deployments'
                    )
                }
            }
        }
        failure {
            slackSend(
                color: 'danger',
                message: "❌ Pipeline failed for ${env.JOB_NAME} - ${env.BUILD_NUMBER} (${env.GIT_COMMIT_SHORT})",
                channel: '#alerts'
            )
        }
    }
}
```

## 4. Deployment Scripts

### Production Deployment Script

```bash
#!/bin/bash
# scripts/deploy-production.sh

set -euo pipefail

# Configuration
NAMESPACE="salesforce-logs"
HELM_CHART_PATH="./helm/salesforce-logs"
REGISTRY="ghcr.io"
IMAGE_NAME="your-org/salesforce-collector"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Logging functions
log_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check prerequisites
check_prerequisites() {
    log_info "Checking prerequisites..."
    
    command -v kubectl >/dev/null 2>&1 || { log_error "kubectl is required but not installed."; exit 1; }
    command -v helm >/dev/null 2>&1 || { log_error "helm is required but not installed."; exit 1; }
    
    # Check cluster connectivity
    if ! kubectl cluster-info >/dev/null 2>&1; then
        log_error "Cannot connect to Kubernetes cluster"
        exit 1
    fi
    
    log_info "Prerequisites check passed"
}

# Validate inputs
validate_inputs() {
    if [ $# -ne 1 ]; then
        log_error "Usage: $0 <image-tag>"
        log_error "Example: $0 v1.2.3"
        exit 1
    fi
    
    IMAGE_TAG="$1"
    
    if [[ ! $IMAGE_TAG =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
        log_error "Image tag must follow semantic versioning (e.g., v1.2.3)"
        exit 1
    fi
    
    log_info "Input validation passed"
}

# Pre-deployment checks
pre_deployment_checks() {
    log_info "Running pre-deployment checks..."
    
    # Check if image exists
    if ! docker manifest inspect "${REGISTRY}/${IMAGE_NAME}:${IMAGE_TAG}" >/dev/null 2>&1; then
        log_error "Image ${REGISTRY}/${IMAGE_NAME}:${IMAGE_TAG} not found"
        exit 1
    fi
    
    # Lint Helm chart
    if ! helm lint "${HELM_CHART_PATH}"; then
        log_error "Helm chart validation failed"
        exit 1
    fi
    
    # Dry run deployment
    if ! helm upgrade --install salesforce-logs "${HELM_CHART_PATH}" \
        --namespace "${NAMESPACE}" \
        --values "${HELM_CHART_PATH}/values-prod.yaml" \
        --set collector.image.tag="${IMAGE_TAG}" \
        --set collector.image.repository="${REGISTRY}/${IMAGE_NAME}" \
        --dry-run >/dev/null; then
        log_error "Helm dry-run failed"
        exit 1
    fi
    
    log_info "Pre-deployment checks passed"
}

# Backup current state
backup_current_state() {
    log_info "Backing up current state..."
    
    BACKUP_DIR="backups/$(date +%Y%m%d_%H%M%S)"
    mkdir -p "${BACKUP_DIR}"
    
    # Backup Helm release
    helm get values salesforce-logs -n "${NAMESPACE}" > "${BACKUP_DIR}/helm-values.yaml" 2>/dev/null || true
    helm get manifest salesforce-logs -n "${NAMESPACE}" > "${BACKUP_DIR}/current-manifest.yaml" 2>/dev/null || true
    
    # Backup ConfigMaps and Secrets
    kubectl get configmaps -n "${NAMESPACE}" -o yaml > "${BACKUP_DIR}/configmaps.yaml" 2>/dev/null || true
    kubectl get secrets -n "${NAMESPACE}" -o yaml > "${BACKUP_DIR}/secrets.yaml" 2>/dev/null || true
    
    log_info "Backup completed in ${BACKUP_DIR}"
    echo "${BACKUP_DIR}" > .last_backup
}

# Deploy application
deploy_application() {
    log_info "Deploying Salesforce Collector ${IMAGE_TAG} to production..."
    
    helm upgrade --install salesforce-logs "${HELM_CHART_PATH}" \
        --namespace "${NAMESPACE}" \
        --create-namespace \
        --values "${HELM_CHART_PATH}/values-prod.yaml" \
        --set collector.image.tag="${IMAGE_TAG}" \
        --set collector.image.repository="${REGISTRY}/${IMAGE_NAME}" \
        --wait \
        --timeout=600s
    
    if [ $? -eq 0 ]; then
        log_info "Deployment successful"
    else
        log_error "Deployment failed"
        exit 1
    fi
}

# Post-deployment validation
post_deployment_validation() {
    log_info "Running post-deployment validation..."
    
    # Wait for pods to be ready
    if ! kubectl wait --for=condition=ready pod \
        -l app=salesforce-collector \
        -n "${NAMESPACE}" \
        --timeout=300s; then
        log_error "Pods failed to become ready"
        return 1
    fi
    
    # Check service endpoints
    if ! kubectl get endpoints -n "${NAMESPACE}" | grep -q salesforce-collector; then
        log_error "Service endpoints not available"
        return 1
    fi
    
    # Health check
    log_info "Running health checks..."
    POD_NAME=$(kubectl get pods -n "${NAMESPACE}" -l app=salesforce-collector -o jsonpath='{.items[0].metadata.name}')
    
    if ! kubectl exec -n "${NAMESPACE}" "${POD_NAME}" -- curl -f http://localhost:8090/health; then
        log_error "Health check failed"
        return 1
    fi
    
    # Check metrics endpoint
    if ! kubectl exec -n "${NAMESPACE}" "${POD_NAME}" -- curl -f http://localhost:8080/metrics >/dev/null; then
        log_error "Metrics endpoint check failed"
        return 1
    fi
    
    log_info "Post-deployment validation passed"
}

# Rollback function
rollback() {
    log_warn "Rolling back deployment..."
    
    helm rollback salesforce-logs -n "${NAMESPACE}"
    
    if [ $? -eq 0 ]; then
        log_info "Rollback successful"
    else
        log_error "Rollback failed"
    fi
}

# Cleanup function
cleanup() {
    log_info "Cleaning up temporary resources..."
    # Add any cleanup logic here
}

# Main execution
main() {
    trap cleanup EXIT
    trap rollback ERR
    
    validate_inputs "$@"
    check_prerequisites
    pre_deployment_checks
    backup_current_state
    deploy_application
    post_deployment_validation
    
    log_info "🎉 Production deployment completed successfully!"
    log_info "Deployed version: ${IMAGE_TAG}"
    log_info "Namespace: ${NAMESPACE}"
    log_info "Monitor the deployment: kubectl get pods -n ${NAMESPACE}"
}

# Run main function with all arguments
main "$@"
```

This comprehensive CI/CD setup provides:

1. **Multi-Platform Support**: GitHub Actions, GitLab CI, and Jenkins pipelines
2. **Security-First Approach**: Vulnerability scanning, secrets detection, and compliance checks
3. **Quality Gates**: Code quality checks, testing, and validation at each stage
4. **Progressive Deployment**: Development → Staging → Production with manual approvals
5. **Rollback Capabilities**: Automatic rollback on failure with backup/restore functionality
6. **Monitoring Integration**: Health checks, metrics validation, and notification systems
7. **Production-Ready**: Comprehensive error handling, logging, and operational scripts

The pipeline ensures that only high-quality, secure code reaches production while maintaining fast feedback loops for developers.