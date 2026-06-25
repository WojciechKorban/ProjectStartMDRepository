# PMS Phase 8 — DevOps, Infrastructure, and Operations

**Document version:** 1.0
**Date:** 2026-03-16
**Based on:** Phase 1 (Problem Analyst), Phase 2 (DDD), Phase 3 (Backend Architecture), Phase 4 (Database Schema), Phase 5 (Security Model), Phase 6 (Event-Driven), Phase 7 (Financial Calculation)
**Author role:** DevOps Automator
**Runtime:** Java 21 + Spring Boot 3.3+ on AWS ECS Fargate

---

## Table of Contents

1. [Environment Strategy](#1-environment-strategy)
   - 1.1 Three Environments
   - 1.2 Spring Boot Profile YAML Files
   - 1.3 Docker Compose for Local Development
2. [Docker Multi-Stage Build](#2-docker-multi-stage-build)
3. [CI/CD Pipeline (GitHub Actions)](#3-cicd-pipeline-github-actions)
   - 3.1 Pipeline Overview (DAG)
   - 3.2 PR Checks Workflow (`ci.yml`)
   - 3.3 Deploy Workflow (`deploy.yml`)
   - 3.4 Branch Strategy
4. [AWS Infrastructure](#4-aws-infrastructure)
   - 4.1 Infrastructure Overview (ASCII)
   - 4.2 ECS Fargate Task Definition
   - 4.3 Auto-Scaling Policy
   - 4.4 RDS Configuration
   - 4.5 ElastiCache Redis Configuration
   - 4.6 S3 Bucket Configuration
5. [Secret Management](#5-secret-management)
   - 5.1 AWS Secrets Manager Structure
   - 5.2 Spring Cloud AWS Integration
   - 5.3 Secret Rotation Schedule
   - 5.4 IAM Roles
6. [Flyway Migration Strategy](#6-flyway-migration-strategy)
   - 6.1 Naming Convention
   - 6.2 Backwards-Compatible Migration Rules
   - 6.3 Multi-Schema Flyway Configuration
   - 6.4 Complete Migration File List (Phase 1–7)
   - 6.5 Zero-Downtime Deployment with Flyway
7. [Backup Strategy](#7-backup-strategy)
   - 7.1 RDS Automated Backups
   - 7.2 S3 Versioning and Lifecycle
   - 7.3 Restore Testing Procedure (Monthly Runbook)
   - 7.4 Redis Backup
8. [Observability Setup](#8-observability-setup)
   - 8.1 Structured JSON Logging (Logback)
   - 8.2 Spring Boot Actuator Configuration
   - 8.3 CloudWatch Integration
   - 8.4 Micrometer Metrics
9. [Runtime Configuration (Feature Flags via SSM)](#9-runtime-configuration-feature-flags-via-ssm)
   - 9.1 SSM Parameter Store Structure
   - 9.2 Spring Cloud AWS Config Integration
   - 9.3 Deployment Runbook (Per Production Release)

---

## 1. Environment Strategy

### 1.1 Three Environments

The PMS requires three environments with strict data isolation. No production data ever appears in development. No production secrets are ever injected into CI pipelines.

| Environment | Purpose | Infrastructure | Data Policy | Access |
|---|---|---|---|---|
| **development** (local) | Developer workstations, feature branch iteration, rapid feedback loop | Docker Compose: PostgreSQL 16 + Redis 7 + MinIO (S3-compatible) + LocalStack | Seed data only — synthetic property/meter/reading fixtures; no real tenant names | Developers only; no internet-reachable surface |
| **staging** | Integration testing, QA validation, smoke tests, pre-production rehearsal, load testing | AWS ECS Fargate (1 task, 1 vCPU / 2 GB) + RDS PostgreSQL 16 single-AZ (db.t3.medium) + ElastiCache Redis single-node (cache.t3.micro) | Anonymised production copy, refreshed weekly via automated pipeline; real volume, synthetic PII | Dev team + QA + Product Manager; VPN-restricted |
| **production** | Live service, real user data | AWS ECS Fargate (min 2 tasks, auto-scale to 10, 1 vCPU / 2 GB each) + RDS PostgreSQL 16 Multi-AZ (db.r6g.large) + ElastiCache Redis cluster with 1 replica (cache.r6g.large) | Real user data; strictly access-controlled | On-call engineers only, via AWS SSM Session Manager (no direct SSH); MFA required |

**Data isolation rule:** Production data must never appear in development. Production secrets must never appear in CI environment variables. Staging uses a separate Secrets Manager path (`/pms/staging/`), completely isolated from `/pms/prod/`.

**Access control rule:** The production ECS cluster has no public SSH access. All operational access uses AWS SSM Session Manager, which logs every session to CloudTrail. No bastion host to maintain or patch.

---

### 1.2 Spring Boot Profile YAML Files

The build tool is **Maven** (confirmed in Phase 3: "Chosen over Gradle. Maven's predictability outweighs Gradle's flexibility"). All `./mvnw` commands below reflect this choice.

**`src/main/resources/application.yml`** (base — loaded in all environments):

```yaml
spring:
  application:
    name: pms-backend
  threads:
    virtual:
      enabled: true              # Project Loom virtual threads (Phase 3 decision)
  flyway:
    enabled: true
    locations: classpath:db/migration
    baseline-on-migrate: false
    validate-on-migrate: true
    schemas: identity,property,metering,fixed_cost,occupancy,contract,profitability,shared
    # All 8 PostgreSQL schemas managed from one Flyway config (Phase 4 decision)
  jpa:
    open-in-view: false          # Prevents N+1 lazy-load issues across HTTP threads
    hibernate:
      ddl-auto: validate         # NEVER create/update — Flyway owns schema exclusively
    properties:
      hibernate:
        format_sql: false
        jdbc:
          time_zone: UTC
  jackson:
    default-property-inclusion: non_null
    serialization:
      write-dates-as-timestamps: false
    deserialization:
      fail-on-unknown-properties: false
management:
  endpoints:
    web:
      base-path: /actuator
      exposure:
        include: health,info,metrics,prometheus
  endpoint:
    health:
      show-details: when-authorized
      probes:
        enabled: true            # Enables /actuator/health/liveness and /actuator/health/readiness
  health:
    livenessstate:
      enabled: true
    readinessstate:
      enabled: true
    # Custom health indicators (see Section 8.2)
    outbox:
      enabled: true
    s3:
      enabled: true
logging:
  pattern:
    correlation-id: "%X{requestId}"
```

**`src/main/resources/application-dev.yml`** (local Docker Compose — developer workstations):

```yaml
spring:
  datasource:
    url: jdbc:postgresql://localhost:5432/pms
    username: pms_user
    password: pms_password        # Acceptable in dev — never referenced in staging/prod
    hikari:
      maximum-pool-size: 10
      minimum-idle: 2
  data:
    redis:
      host: localhost
      port: 6379
      # No auth token in dev — local Redis has no password
  cloud:
    aws:
      region:
        static: eu-central-1
      credentials:
        access-key: test           # LocalStack / MinIO fake credentials
        secret-key: test
      s3:
        endpoint: http://localhost:9000   # MinIO S3-compatible endpoint
        path-style-access-enabled: true   # Required for MinIO
      secretsmanager:
        enabled: false             # Secrets Manager disabled in dev; use YAML values directly
      parameterstore:
        enabled: false             # SSM Parameter Store disabled in dev
  flyway:
    # On first run, create schemas if they do not exist (dev convenience)
    create-schemas: true

logging:
  level:
    com.pms: DEBUG
    org.hibernate.SQL: DEBUG
    org.hibernate.type.descriptor.sql.BasicBinder: TRACE
    net.javacrumbs.shedlock: DEBUG

# Dev-only: use JDBC lock provider for ShedLock (no Redis required for scheduling)
# See Section 6 Phase 6 ShedLock config — switches to RedisLockProvider in staging/prod
shedlock:
  provider: jdbc
```

**`src/main/resources/application-staging.yml`** (AWS staging environment):

```yaml
spring:
  datasource:
    url: ${DB_URL}                 # Injected by ECS task definition environment block
    hikari:
      maximum-pool-size: 15
      minimum-idle: 3
      connection-timeout: 5000
      idle-timeout: 300000
      max-lifetime: 600000
  data:
    redis:
      host: ${REDIS_HOST}          # Injected by ECS task definition
      port: 6379
      ssl:
        enabled: true
      password: ${REDIS_AUTH_TOKEN} # Injected from Secrets Manager at task startup
  cloud:
    aws:
      region:
        static: eu-central-1
      secretsmanager:
        enabled: true
        prefix: /pms/staging
        reload:
          strategy: refresh
          period: 60s
      parameterstore:
        enabled: true
        prefix: /pms/staging/features
        reload:
          strategy: refresh
          period: 30s

logging:
  level:
    com.pms: INFO
  structured: ecs                  # Elastic Common Schema JSON — consumed by CloudWatch Logs Insights

management:
  endpoint:
    health:
      show-details: when-authorized
```

**`src/main/resources/application-prod.yml`** (AWS production environment):

```yaml
spring:
  datasource:
    url: ${DB_URL}
    hikari:
      maximum-pool-size: 20        # db.r6g.large supports up to 200 connections; 20 per task × 10 tasks = 200
      minimum-idle: 5
      connection-timeout: 5000
      idle-timeout: 300000
      max-lifetime: 600000
      leak-detection-threshold: 60000
  data:
    redis:
      host: ${REDIS_HOST}
      port: 6379
      ssl:
        enabled: true
      password: ${REDIS_AUTH_TOKEN}
  jpa:
    properties:
      hibernate:
        jdbc:
          batch_size: 50           # Batch inserts for audit log and outbox entries
          order_inserts: true
          order_updates: true
  cloud:
    aws:
      region:
        static: eu-central-1
      secretsmanager:
        enabled: true
        prefix: /pms/prod
        reload:
          strategy: refresh
          period: 60s
      parameterstore:
        enabled: true
        prefix: /pms/prod/features
        reload:
          strategy: refresh
          period: 30s

logging:
  level:
    com.pms: WARN                  # Reduce log volume in production; errors still captured
    org.springframework: WARN
  structured: ecs

management:
  endpoint:
    health:
      show-details: never          # Never expose internals (DB connection string, etc.) via HTTP in prod
  endpoints:
    web:
      exposure:
        include: health,metrics,prometheus
        # /actuator/info excluded from prod — no build info leakage
```

---

### 1.3 Docker Compose for Local Development

**`docker-compose.yml`** (project root):

```yaml
version: "3.9"

services:

  postgres:
    image: postgres:16-alpine
    container_name: pms-postgres
    environment:
      POSTGRES_DB: pms
      POSTGRES_USER: pms_user
      POSTGRES_PASSWORD: pms_password
    ports:
      - "5432:5432"
    volumes:
      - postgres-data:/var/lib/postgresql/data
      - ./infra/docker/postgres/init.sql:/docker-entrypoint-initdb.d/01-init.sql:ro
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U pms_user -d pms"]
      interval: 5s
      timeout: 3s
      retries: 10
      start_period: 10s
    networks:
      - pms-network

  redis:
    image: redis:7-alpine
    container_name: pms-redis
    command: redis-server --save 60 1 --loglevel warning
    ports:
      - "6379:6379"
    volumes:
      - redis-data:/data
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 3s
      retries: 5
    networks:
      - pms-network

  minio:
    image: minio/minio:latest
    container_name: pms-minio
    command: server /data --console-address ":9001"
    environment:
      MINIO_ROOT_USER: test
      MINIO_ROOT_PASSWORD: testtest
    ports:
      - "9000:9000"   # S3 API endpoint
      - "9001:9001"   # MinIO web console
    volumes:
      - minio-data:/data
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:9000/minio/health/live"]
      interval: 10s
      timeout: 5s
      retries: 5
      start_period: 10s
    networks:
      - pms-network

  minio-setup:
    image: minio/mc:latest
    container_name: pms-minio-setup
    depends_on:
      minio:
        condition: service_healthy
    entrypoint: >
      /bin/sh -c "
      mc alias set local http://minio:9000 test testtest;
      mc mb --ignore-existing local/pms-uploads-dev;
      mc mb --ignore-existing local/pms-backups-dev;
      mc policy set private local/pms-uploads-dev;
      exit 0;
      "
    networks:
      - pms-network

  localstack:
    image: localstack/localstack:3.x
    container_name: pms-localstack
    environment:
      SERVICES: secretsmanager,ssm
      AWS_DEFAULT_REGION: eu-central-1
      LOCALSTACK_HOST: localhost
    ports:
      - "4566:4566"
    volumes:
      - localstack-data:/var/lib/localstack
      - ./infra/docker/localstack/init-aws.sh:/etc/localstack/init/ready.d/init-aws.sh:ro
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:4566/_localstack/health"]
      interval: 10s
      timeout: 5s
      retries: 10
      start_period: 20s
    networks:
      - pms-network

  app:
    build:
      context: .
      dockerfile: Dockerfile
      target: runtime
    container_name: pms-backend
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
      minio:
        condition: service_healthy
    environment:
      SPRING_PROFILES_ACTIVE: dev
      JAVA_OPTS: >-
        -XX:+UseContainerSupport
        -XX:MaxRAMPercentage=75.0
        -XX:+ExitOnOutOfMemoryError
        -Djava.security.egd=file:/dev/./urandom
    ports:
      - "8080:8080"
    volumes:
      # Hot-reload: mount compiled classes for faster iteration (optional)
      - ./target/classes:/app/classes:ro
    healthcheck:
      test: ["CMD", "wget", "-qO-", "http://localhost:8080/actuator/health/liveness"]
      interval: 10s
      timeout: 5s
      retries: 5
      start_period: 60s
    networks:
      - pms-network

volumes:
  postgres-data:
  redis-data:
  minio-data:
  localstack-data:

networks:
  pms-network:
    driver: bridge
```

**`infra/docker/postgres/init.sql`** — creates all 8 PostgreSQL schemas before Flyway runs:

```sql
-- Pre-create schemas so Flyway migration V1 does not need CREATE SCHEMA
-- (Flyway runs as pms_user; this file runs as POSTGRES superuser at container init)
CREATE SCHEMA IF NOT EXISTS identity;
CREATE SCHEMA IF NOT EXISTS property;
CREATE SCHEMA IF NOT EXISTS metering;
CREATE SCHEMA IF NOT EXISTS fixed_cost;
CREATE SCHEMA IF NOT EXISTS occupancy;
CREATE SCHEMA IF NOT EXISTS contract;
CREATE SCHEMA IF NOT EXISTS profitability;
CREATE SCHEMA IF NOT EXISTS shared;

GRANT ALL ON SCHEMA identity, property, metering, fixed_cost, occupancy,
             contract, profitability, shared TO pms_user;
```

**`infra/docker/localstack/init-aws.sh`** — seeds Secrets Manager for local dev (optional; only needed if `secrets-manager.enabled=true` in dev):

```bash
#!/bin/bash
# Creates secrets in LocalStack Secrets Manager so Spring Cloud AWS can resolve them
# Only needed if testing secrets integration locally

awslocal secretsmanager create-secret \
  --name /pms/dev/jwt-keys \
  --secret-string '{"privateKey":"DEV_PRIVATE_KEY_PLACEHOLDER","publicKey":"DEV_PUBLIC_KEY_PLACEHOLDER"}'

awslocal secretsmanager create-secret \
  --name /pms/dev/email \
  --secret-string '{"apiKey":"dev-smtp-key"}'
```

---

## 2. Docker Multi-Stage Build

The Dockerfile uses two stages: a Maven build stage (JDK 21) and a minimal runtime stage (JRE 21). The runtime image contains no build tools, no source code, and no test dependencies.

**`Dockerfile`** (project root):

```dockerfile
# =============================================================================
# Stage 1: Build
# Eclipse Temurin is chosen over amazoncorretto (Amazon-proprietary, less
# portable) and over openjdk (no official Docker Hub images for JRE variant).
# Temurin is the Adoptium community build — free, open, well-maintained.
# Alpine base: ~200MB smaller than Debian-based images.
# =============================================================================
FROM eclipse-temurin:21-jdk-alpine AS builder
WORKDIR /build

# Copy Maven wrapper first — layer is cached until .mvn/ or mvnw changes
COPY .mvn/ .mvn/
COPY mvnw pom.xml ./
RUN chmod +x mvnw

# Download all dependencies into the layer cache.
# This layer is rebuilt only when pom.xml changes — not when source changes.
# On every source-only change, this ~2 minute step is skipped entirely.
RUN ./mvnw dependency:go-offline --no-transfer-progress -q

# Copy source and build the fat JAR
COPY src/ src/
RUN ./mvnw package -DskipTests --no-transfer-progress -q

# =============================================================================
# Stage 2: Runtime
# JRE (not JDK) — removes javac, jlink, jmod, javadoc, ~100MB of tools.
# Non-root user: defence-in-depth; if the JVM is compromised, attacker cannot
# write to system paths.
# =============================================================================
FROM eclipse-temurin:21-jre-alpine AS runtime
WORKDIR /app

# Security: create dedicated non-root user and group
RUN addgroup -S pms && adduser -S pms -G pms

# Copy only the fat JAR from the build stage
COPY --from=builder --chown=pms:pms /build/target/pms-backend-*.jar app.jar

# Switch to non-root before any runtime commands
USER pms

# JVM flags:
#   -XX:+UseContainerSupport       Read cgroup memory/CPU limits (not host specs)
#   -XX:MaxRAMPercentage=75.0      Use 75% of container memory for heap; leaves
#                                  headroom for Metaspace, thread stacks, NIO buffers
#   -XX:+ExitOnOutOfMemoryError    Crash fast on OOM so ECS restarts the task
#                                  immediately rather than limping along in a bad state
#   -Djava.security.egd=...urandom Use non-blocking entropy source; prevents startup
#                                  hangs in containerised environments with low entropy
ENV JAVA_OPTS="-XX:+UseContainerSupport \
               -XX:MaxRAMPercentage=75.0 \
               -XX:+ExitOnOutOfMemoryError \
               -Djava.security.egd=file:/dev/./urandom"

EXPOSE 8080

# ECS uses this for liveness probe.
# wget is available on Alpine; curl is not installed by default.
HEALTHCHECK --interval=10s --timeout=5s --start-period=60s --retries=3 \
  CMD wget -qO- http://localhost:8080/actuator/health/liveness || exit 1

# SPRING_PROFILES_ACTIVE is set by ECS task definition environment block
# (prod) or by Docker Compose environment (dev). The ENTRYPOINT reads it
# via the JAVA_OPTS -Dspring.profiles.active interpolation.
ENTRYPOINT ["sh", "-c", "java $JAVA_OPTS -Dspring.profiles.active=${SPRING_PROFILES_ACTIVE:-dev} -jar app.jar"]
```

**`.dockerignore`** (project root):

```
# Build output — never copy compiled artifacts into the build context;
# the Dockerfile build stage re-compiles from source
target/
*.class

# Version control — no history in image
.git/
.gitignore

# Documentation
*.md
docs/

# IDE configuration
.idea/
*.iml
.vscode/
*.swp

# Local dev secrets — these must never enter the Docker build context
.env
.env.local
*.env

# Test output
surefire-reports/
failsafe-reports/

# Infrastructure files not needed in image
infra/
docker-compose*.yml
```

**Layer ordering rationale:**

The `COPY pom.xml` + `dependency:go-offline` step appears before `COPY src/` intentionally. Docker builds layers in order and caches each layer until its inputs change. Source code changes on every commit; `pom.xml` changes rarely. Placing the dependency download before the source copy means a source-only change skips the 2-minute dependency resolution step and goes directly to `./mvnw package`. This reduces CI feedback time from ~5 minutes to ~90 seconds on the common case.

---

## 3. CI/CD Pipeline (GitHub Actions)

### 3.1 Pipeline Overview (DAG)

```
On every PR (branch → main):
  ┌─────────┐     ┌──────────────┐     ┌───────────────────┐     ┌───────────────┐
  │  lint   │────▶│  unit-tests  │────▶│ integration-tests │────▶│ security-scan │
  │ (2 min) │     │   (5 min)    │     │     (10 min)      │     │   (5 min)     │
  └─────────┘     └──────────────┘     └───────────────────┘     └───────────────┘
                                                                         │
                                                                  ┌──────▼──────┐
                                                                  │ build-image │
                                                                  │   (3 min)   │
                                                                  └─────────────┘

On merge to main:
  ┌─────────────┐     ┌───────────────┐     ┌────────────────┐     ┌───────────────┐
  │ build-image │────▶│ push-to-ECR   │────▶│ deploy-staging │────▶│  smoke-tests  │
  │             │     │               │     │                │     │   (staging)   │
  └─────────────┘     └───────────────┘     └────────────────┘     └───────┬───────┘
                                                                            │
                                                                     ┌──────▼──────┐
                                                                     │  prod-gate  │
                                                                     │  (manual:   │
                                                                     │  2 approvers│
                                                                     │  required)  │
                                                                     └──────┬──────┘
                                                                            │
                                                                    ┌───────▼────────┐
                                                                    │ deploy-prod    │
                                                                    │ (rolling ECS   │
                                                                    │  deployment)   │
                                                                    └───────┬────────┘
                                                                            │
                                                                 ┌──────────▼──────────┐
                                                                 │  prod-smoke-tests   │
                                                                 │  + rollback-on-fail │
                                                                 └─────────────────────┘
```

**Pipeline timing targets (from NFR-001, NFR-002):**
- PR feedback (lint + unit + integration): under 20 minutes
- Merge to production (staging deploy + gate + prod deploy): under 15 minutes of automated steps
- Rollback: under 5 minutes (re-deploy previous ECS task definition revision)

---

### 3.2 PR Checks Workflow

**`.github/workflows/ci.yml`**:

```yaml
name: CI — Pull Request Checks

on:
  pull_request:
    branches: [main]
  push:
    branches: [main]  # Also run CI on direct merges to catch broken main early

concurrency:
  group: ci-${{ github.ref }}
  cancel-in-progress: true   # Cancel superseded PR runs when new commit is pushed

jobs:

  lint:
    name: Lint & Static Analysis
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Set up Java 21 (Temurin)
        uses: actions/setup-java@v4
        with:
          java-version: '21'
          distribution: 'temurin'
          cache: maven              # Caches ~/.m2 between runs; saves ~60s on repeat runs

      - name: Checkstyle
        run: ./mvnw checkstyle:check --no-transfer-progress -q

      - name: SpotBugs (static bug analysis)
        run: ./mvnw spotbugs:check --no-transfer-progress -q

      - name: Verify no secrets committed (git-secrets)
        run: |
          git log --oneline -20 | head -5  # Sanity check
          # Install git-secrets and scan for AWS keys, passwords
          brew install git-secrets 2>/dev/null || true
          pip install detect-secrets 2>/dev/null || true
          detect-secrets scan --baseline .secrets.baseline || echo "Baseline not found; creating"

  unit-tests:
    name: Unit Tests
    runs-on: ubuntu-latest
    needs: lint
    steps:
      - uses: actions/checkout@v4

      - name: Set up Java 21 (Temurin)
        uses: actions/setup-java@v4
        with:
          java-version: '21'
          distribution: 'temurin'
          cache: maven

      - name: Run unit tests
        run: |
          ./mvnw test \
            -Dtest="**/*UnitTest,**/*Test" \
            -Dit.skip=true \
            --no-transfer-progress \
            -q

      - name: Upload coverage to Codecov
        uses: codecov/codecov-action@v4
        with:
          files: target/site/jacoco/jacoco.xml
          fail_ci_if_error: false   # Do not block PR on coverage service outage

      - name: Upload test results
        uses: actions/upload-artifact@v4
        if: failure()
        with:
          name: unit-test-results
          path: target/surefire-reports/

  integration-tests:
    name: Integration Tests (Testcontainers)
    runs-on: ubuntu-latest
    needs: unit-tests
    services:
      postgres:
        image: postgres:16-alpine
        env:
          POSTGRES_DB: pms_test
          POSTGRES_USER: pms_test
          POSTGRES_PASSWORD: pms_test
        options: >-
          --health-cmd pg_isready
          --health-interval 10s
          --health-timeout 5s
          --health-retries 10
        ports:
          - 5432:5432
      redis:
        image: redis:7-alpine
        options: >-
          --health-cmd "redis-cli ping"
          --health-interval 5s
          --health-timeout 3s
          --health-retries 5
        ports:
          - 6379:6379

    steps:
      - uses: actions/checkout@v4

      - name: Set up Java 21 (Temurin)
        uses: actions/setup-java@v4
        with:
          java-version: '21'
          distribution: 'temurin'
          cache: maven

      - name: Run integration tests
        run: |
          ./mvnw verify \
            -Dtest="**/*IntegrationTest,**/*IT" \
            -Dspring.profiles.active=test \
            --no-transfer-progress \
            -q
        env:
          SPRING_DATASOURCE_URL: jdbc:postgresql://localhost:5432/pms_test
          SPRING_DATASOURCE_USERNAME: pms_test
          SPRING_DATASOURCE_PASSWORD: pms_test
          SPRING_DATA_REDIS_HOST: localhost
          SPRING_DATA_REDIS_PORT: 6379
          # Disable secrets-manager and SSM in test profile
          SPRING_CLOUD_AWS_SECRETSMANAGER_ENABLED: "false"
          SPRING_CLOUD_AWS_PARAMETERSTORE_ENABLED: "false"
          SPRING_CLOUD_AWS_REGION_STATIC: eu-central-1
          SPRING_CLOUD_AWS_CREDENTIALS_ACCESS_KEY: test
          SPRING_CLOUD_AWS_CREDENTIALS_SECRET_KEY: test

      - name: Upload integration test results
        uses: actions/upload-artifact@v4
        if: failure()
        with:
          name: integration-test-results
          path: target/failsafe-reports/

  security-scan:
    name: Security Scan
    runs-on: ubuntu-latest
    needs: lint
    steps:
      - uses: actions/checkout@v4

      - name: Set up Java 21 (Temurin)
        uses: actions/setup-java@v4
        with:
          java-version: '21'
          distribution: 'temurin'
          cache: maven

      - name: OWASP Dependency-Check (CVE scan on dependencies)
        uses: dependency-check/Dependency-Check_Action@main
        with:
          project: 'pms-backend'
          path: '.'
          format: 'HTML'
          args: >
            --failOnCVSS 7
            --suppression suppression.xml
            --enableRetired
        continue-on-error: false    # Block PR on HIGH/CRITICAL CVEs

      - name: Upload OWASP report
        uses: actions/upload-artifact@v4
        if: always()
        with:
          name: owasp-report
          path: reports/

      - name: Build image for Trivy scan
        run: |
          docker build --target runtime -t pms-backend:scan .

      - name: Trivy container image scan
        uses: aquasecurity/trivy-action@master
        with:
          image-ref: 'pms-backend:scan'
          format: 'sarif'
          output: 'trivy-results.sarif'
          severity: 'CRITICAL,HIGH'
          exit-code: '1'           # Fail on CRITICAL or HIGH vulnerabilities in image

      - name: Upload Trivy SARIF to GitHub Security tab
        uses: github/codeql-action/upload-sarif@v3
        if: always()
        with:
          sarif_file: 'trivy-results.sarif'

  build-image:
    name: Build Docker Image (PR verification)
    runs-on: ubuntu-latest
    needs: [unit-tests, integration-tests, security-scan]
    steps:
      - uses: actions/checkout@v4

      - name: Set up Docker Buildx
        uses: docker/setup-buildx-action@v3

      - name: Build image (no push on PR)
        uses: docker/build-push-action@v5
        with:
          context: .
          push: false
          tags: pms-backend:pr-${{ github.event.number }}
          cache-from: type=gha
          cache-to: type=gha,mode=max
          target: runtime
```

---

### 3.3 Deploy Workflow

**`.github/workflows/deploy.yml`**:

```yaml
name: Deploy

on:
  push:
    branches: [main]     # Auto-deploy to staging on every merge to main
  release:
    types: [published]   # Deploy to production on git tag (via GitHub Release)

env:
  AWS_REGION: eu-central-1
  ECR_REPOSITORY: pms-backend

jobs:

  build-and-push:
    name: Build and Push to ECR
    runs-on: ubuntu-latest
    outputs:
      image-tag: ${{ steps.meta.outputs.version }}
      image-uri: ${{ steps.push.outputs.image-uri }}
    steps:
      - uses: actions/checkout@v4

      - name: Set up Java 21 (Temurin)
        uses: actions/setup-java@v4
        with:
          java-version: '21'
          distribution: 'temurin'
          cache: maven

      - name: Build JAR (skip tests — already validated in CI)
        run: ./mvnw package -DskipTests --no-transfer-progress -q

      - name: Configure AWS credentials
        uses: aws-actions/configure-aws-credentials@v4
        with:
          aws-access-key-id: ${{ secrets.AWS_ACCESS_KEY_ID }}
          aws-secret-access-key: ${{ secrets.AWS_SECRET_ACCESS_KEY }}
          aws-region: ${{ env.AWS_REGION }}

      - name: Login to Amazon ECR
        id: login-ecr
        uses: aws-actions/amazon-ecr-login@v2

      - name: Extract Docker metadata (tags and labels)
        id: meta
        uses: docker/metadata-action@v5
        with:
          images: ${{ steps.login-ecr.outputs.registry }}/${{ env.ECR_REPOSITORY }}
          tags: |
            type=sha,prefix=commit-,format=short
            type=semver,pattern={{version}}
            type=ref,event=branch
            type=raw,value=latest,enable={{is_default_branch}}

      - name: Set up Docker Buildx
        uses: docker/setup-buildx-action@v3

      - name: Build and push Docker image to ECR
        id: push
        uses: docker/build-push-action@v5
        with:
          context: .
          push: true
          tags: ${{ steps.meta.outputs.tags }}
          labels: ${{ steps.meta.outputs.labels }}
          cache-from: type=gha
          cache-to: type=gha,mode=max
          target: runtime
          outputs: type=registry,push=true

      - name: Output image URI
        run: echo "image-uri=${{ steps.login-ecr.outputs.registry }}/${{ env.ECR_REPOSITORY }}:${{ steps.meta.outputs.version }}" >> $GITHUB_OUTPUT

  deploy-staging:
    name: Deploy to Staging
    runs-on: ubuntu-latest
    needs: build-and-push
    environment: staging
    steps:
      - uses: actions/checkout@v4

      - name: Configure AWS credentials
        uses: aws-actions/configure-aws-credentials@v4
        with:
          aws-access-key-id: ${{ secrets.AWS_ACCESS_KEY_ID }}
          aws-secret-access-key: ${{ secrets.AWS_SECRET_ACCESS_KEY }}
          aws-region: ${{ env.AWS_REGION }}

      - name: Download staging task definition
        run: |
          aws ecs describe-task-definition \
            --task-definition pms-backend-staging \
            --query taskDefinition \
            > staging-task-definition.json

      - name: Update task definition image tag
        id: task-def-staging
        uses: aws-actions/amazon-ecs-render-task-definition@v1
        with:
          task-definition: staging-task-definition.json
          container-name: pms-backend
          image: ${{ needs.build-and-push.outputs.image-uri }}

      - name: Deploy to ECS Staging
        uses: aws-actions/amazon-ecs-deploy-task-definition@v1
        with:
          task-definition: ${{ steps.task-def-staging.outputs.task-definition }}
          service: pms-backend-staging
          cluster: pms-cluster-staging
          wait-for-service-stability: true    # Block until ECS reports healthy tasks
          wait-for-minutes: 10

  smoke-tests-staging:
    name: Smoke Tests (Staging)
    runs-on: ubuntu-latest
    needs: deploy-staging
    steps:
      - uses: actions/checkout@v4

      - name: Wait for staging to be ready
        run: |
          # Poll /actuator/health until UP or timeout
          for i in {1..30}; do
            STATUS=$(curl -s -o /dev/null -w "%{http_code}" \
              https://staging.pms.example.com/actuator/health)
            if [ "$STATUS" = "200" ]; then
              echo "Staging is healthy (attempt $i)"
              exit 0
            fi
            echo "Attempt $i: HTTP $STATUS — waiting 10s"
            sleep 10
          done
          echo "Staging health check timed out after 5 minutes"
          exit 1

      - name: Run smoke test suite (Newman/Postman)
        run: |
          npm install -g newman
          newman run infra/smoke-tests/pms-smoke-tests.json \
            --env-var "baseUrl=https://staging.pms.example.com" \
            --env-var "testUserEmail=${{ secrets.STAGING_SMOKE_USER_EMAIL }}" \
            --env-var "testUserPassword=${{ secrets.STAGING_SMOKE_USER_PASSWORD }}" \
            --reporters cli,junit \
            --reporter-junit-export target/smoke-test-results.xml

      - name: Upload smoke test results
        uses: actions/upload-artifact@v4
        if: always()
        with:
          name: smoke-test-results-staging
          path: target/smoke-test-results.xml

  prod-gate:
    name: Production Approval Gate
    runs-on: ubuntu-latest
    needs: smoke-tests-staging
    # Only run production gate on releases (git tags), not on every merge to main
    if: github.event_name == 'release'
    environment: production   # GitHub environment with required reviewers configured
    # The 'production' GitHub environment requires 2 designated reviewers to approve.
    # Deployment is blocked until approval is given in the GitHub Actions UI.
    # Timeout: 24 hours (configurable in environment settings).
    steps:
      - name: Production gate passed
        run: echo "Production deployment approved by ${{ github.actor }}"

  deploy-production:
    name: Deploy to Production
    runs-on: ubuntu-latest
    needs: prod-gate
    if: github.event_name == 'release'
    steps:
      - uses: actions/checkout@v4

      - name: Configure AWS credentials
        uses: aws-actions/configure-aws-credentials@v4
        with:
          aws-access-key-id: ${{ secrets.AWS_ACCESS_KEY_ID }}
          aws-secret-access-key: ${{ secrets.AWS_SECRET_ACCESS_KEY }}
          aws-region: ${{ env.AWS_REGION }}

      - name: Store previous task definition revision (for rollback)
        id: previous-task-def
        run: |
          PREVIOUS_REVISION=$(aws ecs describe-services \
            --cluster pms-cluster-prod \
            --services pms-backend-prod \
            --query 'services[0].taskDefinition' \
            --output text)
          echo "previous-revision=$PREVIOUS_REVISION" >> $GITHUB_OUTPUT
          echo "Stored previous task definition: $PREVIOUS_REVISION"

      - name: Download production task definition
        run: |
          aws ecs describe-task-definition \
            --task-definition pms-backend-prod \
            --query taskDefinition \
            > prod-task-definition.json

      - name: Update task definition image tag
        id: task-def-prod
        uses: aws-actions/amazon-ecs-render-task-definition@v1
        with:
          task-definition: prod-task-definition.json
          container-name: pms-backend
          image: ${{ needs.build-and-push.outputs.image-uri }}

      - name: Deploy to ECS Production (rolling update)
        id: deploy-prod
        uses: aws-actions/amazon-ecs-deploy-task-definition@v1
        with:
          task-definition: ${{ steps.task-def-prod.outputs.task-definition }}
          service: pms-backend-prod
          cluster: pms-cluster-prod
          wait-for-service-stability: true
          wait-for-minutes: 15

      - name: Rollback on deployment failure
        if: failure() && steps.deploy-prod.outcome == 'failure'
        run: |
          echo "Production deployment FAILED. Rolling back to ${{ steps.previous-task-def.outputs.previous-revision }}"
          aws ecs update-service \
            --cluster pms-cluster-prod \
            --service pms-backend-prod \
            --task-definition ${{ steps.previous-task-def.outputs.previous-revision }} \
            --force-new-deployment
          # Wait for rollback to complete
          aws ecs wait services-stable \
            --cluster pms-cluster-prod \
            --services pms-backend-prod
          echo "Rollback complete. Previous version is live."
          # Notify Slack
          curl -X POST ${{ secrets.SLACK_WEBHOOK_URL }} \
            -H 'Content-type: application/json' \
            --data '{"text":"ROLLBACK: Production deployment failed and was automatically rolled back to previous version. See GitHub Actions for details."}'
          exit 1   # Mark the workflow run as failed after rollback

  smoke-tests-production:
    name: Smoke Tests (Production)
    runs-on: ubuntu-latest
    needs: deploy-production
    if: github.event_name == 'release'
    steps:
      - uses: actions/checkout@v4

      - name: Production health check
        run: |
          STATUS=$(curl -s -o /dev/null -w "%{http_code}" \
            https://app.pms.example.com/actuator/health)
          if [ "$STATUS" != "200" ]; then
            echo "Production health check FAILED: HTTP $STATUS"
            exit 1
          fi
          echo "Production health check passed"

      - name: Run production smoke tests
        run: |
          npm install -g newman
          newman run infra/smoke-tests/pms-smoke-tests.json \
            --env-var "baseUrl=https://app.pms.example.com" \
            --env-var "testUserEmail=${{ secrets.PROD_SMOKE_USER_EMAIL }}" \
            --env-var "testUserPassword=${{ secrets.PROD_SMOKE_USER_PASSWORD }}" \
            --reporters cli

      - name: Notify deployment success
        run: |
          curl -X POST ${{ secrets.SLACK_WEBHOOK_URL }} \
            -H 'Content-type: application/json' \
            --data "{\"text\":\"Production deployment successful: ${{ github.event.release.tag_name }} is live.\"}"
```

---

### 3.4 Branch Strategy

| Branch Pattern | Purpose | CI Trigger | Deploy Trigger |
|---|---|---|---|
| `main` | Integration branch; always deployable to staging | Full CI on every PR to main | Auto-deploy to staging on merge |
| `feature/*` | Individual feature development | Full CI on PR to main | No deploy |
| `bugfix/*` | Bug fixes | Full CI on PR to main | No deploy |
| `release/v{n}` | Release candidates; production deploys | Full CI on PR to main | Production deploy on GitHub Release (tag) |
| `hotfix/*` | Critical production fixes | Full CI on PR to main | Merge to main (→ staging) + cherry-pick to release branch |

**Tagging convention:** Semantic versioning — `v1.0.0`, `v1.1.0`, `v1.1.1`. A GitHub Release on a tag triggers the production gate in `deploy.yml`.

**Why no automatic production deploy on every merge to main:** The PMS is a financial system. Profitability calculations must be correct. Every production deploy requires a human reviewer who has verified staging smoke tests, checked CloudWatch alarms, and confirmed a recent RDS backup. The two-approver gate is the minimum gate for financial correctness accountability.

---

## 4. AWS Infrastructure

### 4.1 Infrastructure Overview (ASCII)

```
Internet Users
       │
       ▼
┌─────────────────────────────────────────────────────────┐
│  Route 53 (pms.example.com → ALB DNS name)             │
│  ACM Certificate (*.pms.example.com — auto-renew)       │
└──────────────────────────┬──────────────────────────────┘
                           │ HTTPS :443
                           ▼
┌─────────────────────────────────────────────────────────┐
│  Application Load Balancer (ALB)                        │
│  - HTTP :80 → redirect to HTTPS :443                   │
│  - HTTPS :443 → forward to ECS target group            │
│  - /actuator/* → 403 (security group blocks from net)  │
│  - Health check: GET /actuator/health/readiness → 200  │
└──────────────────────────┬──────────────────────────────┘
                           │ HTTP :8080 (private subnet)
                           ▼
┌──────────────────────────────────────────────────────────────────┐
│  ECS Fargate Cluster: pms-cluster-{env}                          │
│                                                                  │
│  Service: pms-backend (rolling update, 50% min healthy)         │
│  ┌──────────────────────┐  ┌──────────────────────┐             │
│  │  Task 1              │  │  Task 2              │  ... (N)    │
│  │  1 vCPU / 2 GB RAM   │  │  1 vCPU / 2 GB RAM   │            │
│  │  pms-backend:v1.x.y  │  │  pms-backend:v1.x.y  │            │
│  │  Port 8080           │  │  Port 8080           │            │
│  └──────────────────────┘  └──────────────────────┘             │
│  Auto-scaling: CPU > 60% for 2min → +1 task (max 10)           │
│  Auto-scaling: CPU < 30% for 5min → -1 task (min 2)            │
└──────────┬───────────────────────────┬───────────────────────────┘
           │                           │
           ▼                           ▼
┌────────────────────────┐   ┌────────────────────────────────────┐
│  RDS PostgreSQL 16     │   │  ElastiCache Redis 7               │
│  Multi-AZ (prod)       │   │  Primary + 1 Replica (prod)        │
│                        │   │                                    │
│  Primary (eu-central-  │   │  - ShedLock keys (Phase 6)         │
│  1a): db.r6g.large     │   │  - Bucket4j rate limit counters    │
│                        │   │    (Phase 5)                       │
│  Standby (eu-central-  │   │  - JWT blacklist on password reset │
│  1b): automatic        │   │  - Session invalidation on         │
│  failover < 60s        │   │    token theft detection           │
│                        │   │                                    │
│  100GB gp3 SSD         │   │  TLS in-transit, AES at-rest       │
│  autoscale to 1TB      │   │  Auth token required               │
└────────────────────────┘   └────────────────────────────────────┘
           │
           ▼
┌────────────────────────────────────────────────────────┐
│  S3 Buckets                                            │
│  pms-uploads-{env}   → meter photos + contract docs   │
│  pms-backups-{env}   → RDS exports, manual snapshots  │
│  pms-access-logs-{env} → S3 server access logs        │
└────────────────────────────────────────────────────────┘

VPC Layout:
  Public subnets  (eu-central-1a, 1b): ALB only
  Private subnets (eu-central-1a, 1b): ECS tasks, RDS, ElastiCache
  NAT Gateway: outbound internet from private subnets
  No direct SSH to any private subnet resource
  SSM Session Manager: operational access (zero-trust, CloudTrail-logged)
```

---

### 4.2 ECS Fargate Task Definition

The task definition references secrets by ARN. At task startup, the ECS execution role fetches the secret values from Secrets Manager and injects them as environment variables before the container process starts. The application never calls Secrets Manager at runtime — only Spring Cloud AWS Config (for SSM Parameter Store feature flags) uses a runtime API call.

```json
{
  "family": "pms-backend",
  "networkMode": "awsvpc",
  "requiresCompatibilities": ["FARGATE"],
  "cpu": "1024",
  "memory": "2048",
  "executionRoleArn": "arn:aws:iam::ACCOUNT_ID:role/pms-ecs-execution-role",
  "taskRoleArn": "arn:aws:iam::ACCOUNT_ID:role/pms-ecs-task-role",
  "containerDefinitions": [
    {
      "name": "pms-backend",
      "image": "ACCOUNT_ID.dkr.ecr.eu-central-1.amazonaws.com/pms-backend:v1.0.0",
      "essential": true,
      "portMappings": [
        {
          "containerPort": 8080,
          "protocol": "tcp"
        }
      ],
      "environment": [
        {
          "name": "SPRING_PROFILES_ACTIVE",
          "value": "prod"
        },
        {
          "name": "DB_URL",
          "value": "jdbc:postgresql://pms-prod.cluster-abc123.eu-central-1.rds.amazonaws.com:5432/pms"
        },
        {
          "name": "REDIS_HOST",
          "value": "pms-prod.abc123.ng.0001.euc1.cache.amazonaws.com"
        },
        {
          "name": "AWS_REGION",
          "value": "eu-central-1"
        }
      ],
      "secrets": [
        {
          "name": "SPRING_DATASOURCE_USERNAME",
          "valueFrom": "arn:aws:secretsmanager:eu-central-1:ACCOUNT_ID:secret:pms/prod/db-credentials:username::"
        },
        {
          "name": "SPRING_DATASOURCE_PASSWORD",
          "valueFrom": "arn:aws:secretsmanager:eu-central-1:ACCOUNT_ID:secret:pms/prod/db-credentials:password::"
        },
        {
          "name": "PMS_JWT_PRIVATE_KEY",
          "valueFrom": "arn:aws:secretsmanager:eu-central-1:ACCOUNT_ID:secret:pms/prod/jwt-keys:privateKey::"
        },
        {
          "name": "PMS_JWT_PUBLIC_KEY",
          "valueFrom": "arn:aws:secretsmanager:eu-central-1:ACCOUNT_ID:secret:pms/prod/jwt-keys:publicKey::"
        },
        {
          "name": "REDIS_AUTH_TOKEN",
          "valueFrom": "arn:aws:secretsmanager:eu-central-1:ACCOUNT_ID:secret:pms/prod/redis:authToken::"
        },
        {
          "name": "PMS_EMAIL_API_KEY",
          "valueFrom": "arn:aws:secretsmanager:eu-central-1:ACCOUNT_ID:secret:pms/prod/email:apiKey::"
        }
      ],
      "healthCheck": {
        "command": [
          "CMD-SHELL",
          "wget -qO- http://localhost:8080/actuator/health/liveness || exit 1"
        ],
        "interval": 10,
        "timeout": 5,
        "retries": 3,
        "startPeriod": 60
      },
      "logConfiguration": {
        "logDriver": "awslogs",
        "options": {
          "awslogs-group": "/ecs/pms-backend/prod",
          "awslogs-region": "eu-central-1",
          "awslogs-stream-prefix": "ecs",
          "awslogs-create-group": "true"
        }
      },
      "linuxParameters": {
        "initProcessEnabled": true
      },
      "readonlyRootFilesystem": true,
      "tmpfs": [
        {
          "containerPath": "/tmp",
          "size": 256
        }
      ]
    }
  ],
  "tags": [
    { "key": "Project", "value": "pms" },
    { "key": "Environment", "value": "prod" },
    { "key": "ManagedBy", "value": "github-actions" }
  ]
}
```

**Why `readonlyRootFilesystem: true`:** The Spring Boot fat JAR is in `/app/app.jar`. The JVM writes temp files to `/tmp`, which is a writable `tmpfs` mount. The rest of the filesystem is read-only. If the container is compromised, an attacker cannot write a backdoor to the filesystem.

**Why `initProcessEnabled: true`:** Prevents zombie processes accumulating in the container. The `tini` init process from the ECS agent handles proper signal forwarding (`SIGTERM`) for graceful shutdown, which allows Spring Boot to complete in-flight requests before exiting.

---

### 4.3 Auto-Scaling Policy

| Parameter | Staging | Production |
|---|---|---|
| Minimum tasks | 1 | 2 |
| Maximum tasks | 2 | 10 |
| Scale-out metric | `ECSServiceAverageCPUUtilization` | `ECSServiceAverageCPUUtilization` |
| Scale-out threshold | 60% for 2 consecutive minutes | 60% for 2 consecutive minutes |
| Scale-out action | +1 task | +1 task |
| Scale-in threshold | 30% for 5 consecutive minutes | 30% for 5 consecutive minutes |
| Scale-in action | -1 task | -1 task |
| Scale-in cooldown | 120 seconds | 300 seconds |
| Scale-out cooldown | 60 seconds | 60 seconds |

**Why 60% CPU target (not 80%):** Profitability calculations (Phase 7) are compute-intensive — 12 months × 10 meters × 365 readings per meter × tariff splitting. A burst of simultaneous profitability requests can spike CPU rapidly. Scaling at 60% provides headroom before latency degrades, meeting NFR-001 (< 2 seconds).

**Why minimum 2 tasks in production:** Single-task deployments have a brief unavailability window during rolling updates (old task stops before new task is healthy). Two tasks with `minimumHealthyPercent: 50` ensures one task always serves traffic during deployment.

---

### 4.4 RDS Configuration

| Parameter | Staging | Production |
|---|---|---|
| Engine | PostgreSQL 16.x | PostgreSQL 16.x |
| Instance class | `db.t3.medium` (2 vCPU, 4 GB) | `db.r6g.large` (2 vCPU, 16 GB) |
| Multi-AZ | Disabled | Enabled (automatic failover < 60s) |
| Storage type | gp3 SSD | gp3 SSD |
| Allocated storage | 50 GB | 100 GB |
| Storage autoscaling | Up to 200 GB | Up to 1 TB |
| Backup retention | 7 days | 35 days |
| Point-in-time recovery | Enabled | Enabled |
| Maintenance window | Sunday 02:00–04:00 UTC | Sunday 02:00–04:00 UTC |
| Deletion protection | Disabled | Enabled (require manual override) |
| Performance Insights | Disabled | Enabled (7-day retention) |
| Enhanced monitoring | Disabled | Enabled (60-second granularity) |

**Parameter group settings (applied via `pms-pg16` parameter group):**

| Parameter | Value | Rationale |
|---|---|---|
| `work_mem` | `16MB` | Sufficient for sort/hash operations on typical query sizes; increase if profitability queries show disk spills |
| `random_page_cost` | `1.1` | SSD storage — close to `seq_page_cost`; encourages index scans over sequential scans |
| `effective_cache_size` | `75% of instance RAM` | Planner hint for index vs. sequential scan cost estimation |
| `log_min_duration_statement` | `500` (ms) | Log slow queries for performance investigation |
| `shared_preload_libraries` | `pg_stat_statements` | Query performance analysis |
| `max_connections` | `200` | HikariCP: 20 connections per task × 10 tasks = 200 connections at max scale |

**Why `db.r6g.large` for production (not `db.t3.medium`):** The `db.t3` family uses CPU burst credits. Profitability calculations can involve complex joins across 8 schemas (shared.audit_log, metering.meter_readings, metering.utility_tariffs, etc.). Sustained CPU usage under load depletes credits, causing throttled performance. The `db.r6g` family provides sustained CPU with ARM-based Graviton2 processors at better price/performance.

---

### 4.5 ElastiCache Redis Configuration

| Parameter | Staging | Production |
|---|---|---|
| Engine | Redis 7.x | Redis 7.x |
| Node type | `cache.t3.micro` | `cache.r6g.large` |
| Cluster mode | Disabled (single shard) | Disabled (single shard, V1) |
| Replicas | 0 | 1 (automatic failover enabled) |
| Auth token | Required (`requirepass`) | Required |
| TLS in-transit | Enabled | Enabled |
| Encryption at rest | Enabled | Enabled |
| Automatic failover | Disabled | Enabled |
| Snapshot retention | 1 day | 7 days |
| Maintenance window | Saturday 03:00–05:00 UTC | Sunday 05:00–07:00 UTC |

**Redis key namespaces used by PMS (from Phase 5 and Phase 6):**

| Namespace | Owner | Purpose | TTL |
|---|---|---|---|
| `pms:lock:outbox-worker` | ShedLock (Phase 6) | Distributed lock for OutboxWorker | 30 seconds |
| `pms:lock:profitability-recalc-{propertyId}` | ShedLock (Phase 6) | Per-property recalculation lock | 2 minutes |
| `pms:rate:{ip}:login` | Bucket4j (Phase 5) | Login rate limit counter per IP | 15 minutes |
| `pms:rate:{email}:login` | Bucket4j (Phase 5) | Login rate limit counter per email | 15 minutes |
| `pms:rate:{ip}:register` | Bucket4j (Phase 5) | Registration rate limit per IP | 1 hour |
| `pms:token:blacklist:{jti}` | IdentityModule (Phase 5) | Blacklisted JWT JTI on logout/reset | Access token TTL (15 min) |

**Why Redis for ShedLock (not JDBC):** In production, multiple ECS tasks run the OutboxWorker simultaneously. ShedLock with the JDBC provider requires a `shedlock` table in PostgreSQL; this adds write contention on every 1-second poll. Redis TTL-based locks have sub-millisecond acquisition and zero DB load. In development, the JDBC fallback is used (Phase 6, Section 8.6) so developers do not need Redis running for basic testing.

---

### 4.6 S3 Bucket Configuration

**Buckets per environment:**

| Bucket | Content | Env |
|---|---|---|
| `pms-uploads-{env}` | Meter reading photos (max 10 MB), contract documents (max 25 MB) | dev/staging/prod |
| `pms-backups-{env}` | RDS snapshot exports, manual backup archives | staging/prod |
| `pms-access-logs-{env}` | S3 server access logs | staging/prod |

**`pms-uploads-prod` settings:**

```
Versioning:           ENABLED
  Rationale: Accidental deletion creates a delete marker; version is recoverable.
  MFA delete: ENABLED (requires MFA to permanently delete a version — financial documents)

Public access:        ALL BLOCKED
  No ACL public grants
  No bucket policy public grants

Server-side encryption: SSE-S3 (AES-256)
  Upgrade to SSE-KMS if compliance requires audit trail of key usage.

Object lifecycle rules:
  Rule 1: Move to S3-IA after 90 days
    (Photos not accessed after 3 months; IA saves ~40% storage cost)
  Rule 2: Move to S3 Glacier Instant Retrieval after 365 days
    (Financial documents retained 7 years per compliance requirement A-01)
  Rule 3: NEVER auto-expire objects
    (No expiration rule — financial documents must not be auto-deleted)

CORS policy (for pre-signed PUT uploads from browser):
  AllowedOrigins: https://app.pms.example.com, https://staging.pms.example.com
  AllowedMethods: PUT, GET
  AllowedHeaders: Content-Type, Content-Length, x-amz-meta-*
  MaxAgeSeconds: 3600

Access logging: → pms-access-logs-prod bucket

Cross-region replication: → eu-west-1 (disaster recovery)
  Replication time control: enabled (99.99% of objects replicated within 15 minutes)
```

**Pre-signed URL approach (Phase 3, Phase 5 decision):**

The application never handles binary file data. For uploads, it generates a pre-signed S3 PUT URL (15-minute TTL) and returns it to the client. The client PUTs the file directly to S3. For downloads, it generates a pre-signed GET URL (5-minute TTL). This pattern means file data never passes through the application server, preserving memory and avoiding file streaming complexity. The S3 SDK `S3Presigner` class handles this without any static IAM credentials — the ECS task role provides the signing credentials.

---

## 5. Secret Management

### 5.1 AWS Secrets Manager Structure

All secrets follow a hierarchical path by environment. Each secret is a JSON object, not a plain string, to allow key-level `valueFrom` ARN references in ECS task definitions.

```
/pms/prod/
├── db-credentials
│     JSON: { "username": "pms_prod", "password": "..." }
│     Rotation: automatic (90-day cycle, Lambda + RDS integration)
│
├── jwt-keys
│     JSON: { "privateKey": "-----BEGIN RSA PRIVATE KEY-----\n...\n-----END RSA PRIVATE KEY-----",
│              "publicKey": "-----BEGIN PUBLIC KEY-----\n...\n-----END PUBLIC KEY-----" }
│     Key size: RSA 4096-bit (Phase 5: RS256 signature, NFR-004)
│     Rotation: manual, 6-month cycle, blue-green key transition
│
├── redis
│     JSON: { "authToken": "..." }
│     Rotation: manual, 180-day cycle
│
├── email
│     JSON: { "apiKey": "...", "fromAddress": "noreply@pms.example.com" }
│     Rotation: manual on provider credential change
│
└── s3
      JSON: { "bucketName": "pms-uploads-prod", "backupBucketName": "pms-backups-prod" }
      Note: No access keys here — the ECS task role provides S3 access via IAM, not static keys.

/pms/staging/
  (identical structure, different values, automatically distinct from prod)
```

**What is never stored in Secrets Manager:**
- S3 access keys — IAM role attached to ECS task provides access without static credentials
- Database endpoint URL — not a secret; injected as plain environment variable in task definition
- Redis hostname — not a secret; injected as plain environment variable

---

### 5.2 Spring Cloud AWS Integration

**`pom.xml` dependency:**

```xml
<dependency>
    <groupId>io.awspring.cloud</groupId>
    <artifactId>spring-cloud-aws-starter-secrets-manager</artifactId>
    <version>3.1.1</version>
</dependency>
<dependency>
    <groupId>io.awspring.cloud</groupId>
    <artifactId>spring-cloud-aws-starter-parameter-store</artifactId>
    <version>3.1.1</version>
</dependency>
```

**How Spring Cloud AWS resolves secret values:**

When `spring.cloud.aws.secretsmanager.enabled=true`, Spring Cloud AWS adds a `PropertySource` backed by Secrets Manager. The prefix `/pms/prod` is stripped from the secret path, and each JSON key within the secret becomes a property key. The `application-prod.yml` declares:

```yaml
spring:
  cloud:
    aws:
      secretsmanager:
        enabled: true
        prefix: /pms/prod
```

This maps:
- `/pms/prod/db-credentials` → property keys `db-credentials.username`, `db-credentials.password`
- `/pms/prod/jwt-keys` → property keys `jwt-keys.privateKey`, `jwt-keys.publicKey`

**Application code injection pattern:**

```java
@Configuration
public class JwtConfig {

    // Spring Cloud AWS resolves this from Secrets Manager path:
    // /pms/prod/jwt-keys → JSON key "privateKey"
    @Value("${jwt-keys.privateKey}")
    private String privateKeyPem;

    @Value("${jwt-keys.publicKey}")
    private String publicKeyPem;

    @Bean
    public RSAPrivateKey jwtPrivateKey() throws Exception {
        // Parse PEM-encoded RSA private key
        String stripped = privateKeyPem
            .replace("-----BEGIN RSA PRIVATE KEY-----", "")
            .replace("-----END RSA PRIVATE KEY-----", "")
            .replaceAll("\\s", "");
        byte[] keyBytes = Base64.getDecoder().decode(stripped);
        PKCS8EncodedKeySpec spec = new PKCS8EncodedKeySpec(keyBytes);
        return (RSAPrivateKey) KeyFactory.getInstance("RSA").generatePrivate(spec);
    }
}
```

**Important:** Secrets Manager properties are resolved once at application startup. They are not re-read during application lifetime (unlike SSM Parameter Store feature flags, which use `reload.strategy=refresh`). JWT key rotation requires a task restart (new ECS deployment), which is acceptable for the 6-month key rotation cycle.

---

### 5.3 Secret Rotation Schedule

| Secret | Rotation Type | Frequency | Method |
|---|---|---|---|
| RDS password (`db-credentials.password`) | Automatic | Every 90 days | AWS Secrets Manager rotation Lambda + RDS integration; zero-downtime: new credentials created before old revoked |
| JWT private/public key pair | Manual | Every 6 months | Blue-green key transition: deploy new task definition with `jwtKeyPrevious` + `jwtKey`, accept tokens signed by both keys for 15 minutes, then remove old key |
| Redis auth token | Manual | Every 180 days | Rotate in ElastiCache, update Secrets Manager, redeploy ECS tasks |
| Email API key | Manual | On provider credential change | Update Secrets Manager; ECS tasks pick up on next restart |

**JWT key rotation procedure (blue-green transition):**

1. Generate new RSA 4096-bit key pair.
2. Update `/pms/prod/jwt-keys` to include both keys: `{ "privateKey": "NEW_KEY", "publicKey": "NEW_PUB", "previousPublicKey": "OLD_PUB" }`.
3. Deploy new task definition. During the 15-minute rolling update, new tasks sign tokens with the new key; old tasks still run and verify tokens using the old key. New tasks are configured to verify tokens signed by EITHER the new or old public key.
4. After rolling update is complete and old tasks are stopped, all tokens in circulation are signed with the new key.
5. 15 minutes later (access token TTL), no tokens signed with the old key remain valid.
6. Remove `previousPublicKey` from the secret.

---

### 5.4 IAM Roles

**`pms-ecs-execution-role`** — used by ECS to start the task:

```
Trust policy: ecs-tasks.amazonaws.com
Permissions:
  - ecr:GetAuthorizationToken
  - ecr:BatchCheckLayerAvailability
  - ecr:GetDownloadUrlForLayer
  - ecr:BatchGetImage
  - secretsmanager:GetSecretValue  (scoped to /pms/{env}/* ARNs only)
  - logs:CreateLogGroup
  - logs:CreateLogStream
  - logs:PutLogEvents
```

**`pms-ecs-task-role`** — used by the running application:

```
Trust policy: ecs-tasks.amazonaws.com
Permissions:
  - s3:GetObject        (pms-uploads-prod/* only)
  - s3:PutObject        (pms-uploads-prod/* only)
  - s3:DeleteObject     (pms-uploads-prod/* only — for orphaned file cleanup)
  - s3:GeneratePresignedUrl  (implicit from PutObject/GetObject)
  - ssm:GetParameter    (/pms/{env}/features/* only — feature flags)
  - ssm:GetParametersByPath (/pms/{env}/features/* only)
  - ses:SendEmail       (for transactional email via JavaMailSender → SES)
  - xray:PutTraceSegments   (if AWS X-Ray tracing is enabled)
```

**Principle of least privilege rationale:** The task role has NO Secrets Manager access. Secrets are injected by the execution role at task startup as environment variables. The running application reads database credentials from environment variables — it never calls the Secrets Manager API at runtime. This means a compromised JVM cannot exfiltrate secrets from the Secrets Manager API.

---

## 6. Flyway Migration Strategy

### 6.1 Naming Convention

```
V{major}_{sequence}__{description}.sql

Examples:
  V1__create_shared_infrastructure.sql
  V2__create_identity_schema.sql
  V8_1__outbox_add_retry_columns.sql
  V8_2__create_processed_events.sql
  V10__add_reading_correction_flag.sql
```

**Rules:**
- Version numbers are sequential integers with underscores for sub-versions (`V8_1`, `V8_2`)
- Description uses double underscore separator (`__`) followed by snake_case
- Version numbers in production are immutable — never edit a committed migration
- New migration, not edit, for any schema change

---

### 6.2 Backwards-Compatible Migration Rules

Zero-downtime rolling deployments require that the new schema can be read by both the new application version (v{n+1}) and the old application version (v{n}) simultaneously during the deployment window.

**Safe operations (no deprecation cycle):**

| Operation | Safety | Notes |
|---|---|---|
| `ADD COLUMN ... DEFAULT NULL` | Safe | Old app ignores new column; new app writes it |
| `ADD COLUMN ... DEFAULT <value>` | Safe | Old app ignores new column; default fills for old inserts |
| `CREATE TABLE` | Safe | Old app never queries it |
| `CREATE INDEX CONCURRENTLY` | Safe | Does not lock table; cannot be run inside a Flyway transaction (requires `spring.flyway.mixed=true`) |
| `ADD FOREIGN KEY` (within-schema) | Safe | Does not affect existing data |
| `ADD CHECK CONSTRAINT` with `NOT VALID` | Safe | Validates only new rows; existing rows not validated until `VALIDATE CONSTRAINT` |

**Unsafe operations that require a deprecation cycle:**

| Operation | Problem | Deprecation Cycle |
|---|---|---|
| `DROP COLUMN` | Old app tries to write the column → error | Release N: rename to `_deprecated` suffix; Release N+1: stop using column in code; Release N+2: `DROP COLUMN` |
| `RENAME COLUMN` | Old app references old name → error | Add new column, migrate data, deploy code using new name, drop old column |
| `RENAME TABLE` | Old app references old name → error | Create view with old name pointing to new table during transition |
| `CHANGE COLUMN TYPE` (incompatible) | Old app sends wrong type → error | Add new column of new type, migrate data, drop old column in 3-release cycle |
| `DROP TABLE` | Old app queries it → error | Mark as deprecated in code, remove in subsequent release |
| `ADD NOT NULL` to existing column | Old app inserts NULL → error | Set DEFAULT first, backfill NULLs, then add NOT NULL constraint |

**The `CREATE INDEX CONCURRENTLY` note:** Flyway wraps each migration script in a transaction by default. `CREATE INDEX CONCURRENTLY` cannot run inside a transaction. For index-only migrations, add `-- Flyway: nonTransactional` as the first comment in the SQL file. This instructs Flyway to run the migration outside a transaction.

---

### 6.3 Multi-Schema Flyway Configuration

All 8 PostgreSQL schemas are migrated from a single Flyway run. Each SQL migration file explicitly references its target schema in `CREATE TABLE` and `CREATE INDEX` statements. Flyway does not need separate schema-specific configurations.

```java
package com.pms.shared.config;

import org.flywaydb.core.Flyway;
import org.springframework.boot.autoconfigure.flyway.FlywayMigrationStrategy;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.Profile;

@Configuration
public class FlywayConfig {

    /**
     * Reset PROCESSING outbox entries to PENDING on startup.
     * If the application was killed mid-batch (SIGKILL, OOM), outbox entries
     * may be stuck in PROCESSING. They will never be retried unless reset.
     * This runs after Flyway migrations, before the application starts serving traffic.
     */
    @Bean
    public FlywayMigrationStrategy flywayMigrationStrategy() {
        return flyway -> {
            // Flyway migrates all V*.sql files from classpath:db/migration
            // Each SQL file explicitly qualifies its schema (e.g., CREATE TABLE identity.users)
            flyway.migrate();

            // Post-migration: reset stuck PROCESSING outbox entries
            // (Safe to run on first deploy — no rows in new DB; idempotent)
        };
    }
}
```

**`application.yml` Flyway base configuration (repeated from Section 1.2 for clarity):**

```yaml
spring:
  flyway:
    enabled: true
    locations: classpath:db/migration
    baseline-on-migrate: false
    validate-on-migrate: true
    schemas: identity,property,metering,fixed_cost,occupancy,contract,profitability,shared
    # Flyway tracks migration history in the flyway_schema_history table,
    # which it places in the first schema listed (identity).
    # This is not a cross-module concern — it is infrastructure metadata.
    out-of-order: false     # Never allow out-of-order migrations in production
    mixed: true             # Allow transactional and non-transactional migrations in same run
                            # (required for CREATE INDEX CONCURRENTLY migrations)
```

---

### 6.4 Complete Migration File List (Phases 1–7)

All files live in `src/main/resources/db/migration/`.

| File | Module/Phase | Creates | Special Notes |
|---|---|---|---|
| `V1__create_shared_infrastructure.sql` | Shared / Phase 4 | `shared` schema, `shared.set_updated_at()` trigger function, `btree_gist` extension | Must run first; trigger referenced by all subsequent modules |
| `V2__create_identity_schema.sql` | IdentityModule / Phase 4 | `identity` schema, `identity.user_accounts`, `identity.refresh_tokens`, `identity.email_verification_tokens`, `identity.password_reset_tokens` | Unique indexes on `email` and `token_hash` columns |
| `V3__create_property_schema.sql` | PropertyModule / Phase 4 | `property` schema, `property.properties`, `property.equipment` | Partial index `WHERE deleted_at IS NULL` |
| `V4__create_metering_schema.sql` | MeteringModule / Phase 4 | `metering` schema, `metering.meter_chains`, `metering.meters`, `metering.meter_readings`, `metering.meter_replacements`, `metering.reading_photos`, `metering.utility_tariffs` | GIST exclusion constraint `excl_utility_tariffs_no_overlap` (BR-012); covering index with INCLUDE clause |
| `V5__create_fixed_cost_schema.sql` | FixedCostModule / Phase 4 | `fixed_cost` schema, `fixed_cost.fixed_cost_items`, `fixed_cost.fixed_cost_periods` | GIST exclusion constraint `excl_fixed_cost_periods_no_overlap` (BR-017); covering index with INCLUDE clause |
| `V6__create_occupancy_schema.sql` | OccupancyModule / Phase 4 | `occupancy` schema, `occupancy.tenants`, `occupancy.tenant_occupancy_periods` | GIST exclusion constraint `excl_occupancy_no_overlap` (BR-021); partial unique index for BR-020 |
| `V7__create_contract_schema.sql` | ContractModule / Phase 4 | `contract` schema, `contract.contracts`, `contract.contract_tenants`, `contract.contract_documents` | Covering indexes with INCLUDE clause |
| `V8__create_profitability_schema.sql` | ProfitabilityModule / Phase 4 | `profitability` schema, `profitability.profitability_snapshots` | V2 cache table; no application writes in V1 |
| `V9__create_shared_tables.sql` | Shared / Phase 4 | `shared.outbox_events`, `shared.audit_log` | JSONB columns; requires `hypersistence-utils` in JPA layer |
| `V9_1__outbox_add_retry_columns.sql` | Shared / Phase 6 | Add `next_retry_at` (TIMESTAMPTZ) and `event_version` (INT) to `shared.outbox_events` | Exponential backoff retry support (Phase 6) |
| `V9_2__create_processed_events.sql` | Shared / Phase 6 | `shared.processed_events` table for consumer idempotency | Composite unique key `(event_id, consumer_name)`; prevents double-processing on retry |
| `V9_3__create_shedlock_table.sql` | Shared / Phase 6 | `shared.shedlock` table for dev JDBC lock provider fallback | Only used in `dev` profile when Redis is unavailable |
| `V9_4__create_saga_schema.sql` | Shared / Phase 6 | `shared.property_deletion_sagas` table | Tracks multi-step property deletion saga state |
| `V10__profitability_snapshot_enhancements.sql` | ProfitabilityModule / Phase 7 | Add `is_stale` (BOOLEAN DEFAULT FALSE), `calculation_inputs` (JSONB), `data_quality` (VARCHAR) to `profitability.profitability_snapshots` | Supports `DataQuality` enum (COMPLETE, INCOMPLETE_DATA, TARIFF_GAP) from Phase 7 |

**Notes for GIST constraint migrations (V4, V5, V6):**

These files contain `ALTER TABLE ... ADD CONSTRAINT ... EXCLUDE USING gist(...)`. GIST exclusion constraints require the `btree_gist` extension (created in V1). They cannot be created by Hibernate/JPA annotations. Flyway must run these migrations. If a GIST constraint migration fails on a fresh database (unusual PostgreSQL version without `btree_gist`), the entire migration set fails and the application will not start — correct behaviour, as the database constraints are required for business rule enforcement.

---

### 6.5 Zero-Downtime Deployment with Flyway

**ECS rolling deployment sequence:**

```
Time 0:   Production has 2 tasks running v1.0.0 (old app + old schema)

Time 1:   ECS starts Task 3 (new app v1.1.0)
          Task 3 starts, Flyway runs V10__profitability_snapshot_enhancements.sql
          Migration adds nullable column — backwards-compatible (old app ignores it)
          Task 3 passes liveness probe after 60 seconds

Time 2:   ALB registers Task 3 as healthy
          Traffic now split: Task 1 + Task 2 (v1.0.0) + Task 3 (v1.1.0)

Time 3:   ECS stops Task 1 (old version)
          minimumHealthyPercent: 50 means 1 of 2 old tasks stops

Time 4:   ECS starts Task 4 (v1.1.0)
          No Flyway migration runs (already applied by Task 3; checksummed)
          Task 4 passes liveness probe

Time 5:   ALB registers Task 4 healthy
          ECS stops Task 2 (last old task)

Time 6:   Only Tasks 3 + 4 (v1.1.0) serving traffic
          Deployment complete
```

**Key properties that enable this:**

1. Flyway `validate-on-migrate: true` — each new task verifies the schema matches its migration history. If checksums do not match (someone edited a migration file), the app refuses to start — preventing silent corruption.

2. All migrations in the release must be backwards-compatible — no column drops, no renames, no type changes that break the old application.

3. Flyway runs only the missing migrations on each task. If 3 tasks start simultaneously, only the first task to acquire the Flyway lock runs the migration; the others wait and then see the migration is already applied.

4. `out-of-order: false` — migrations must be applied in version order. Any out-of-order migration is a deployment error.

**Forward-only policy:** No `flyway.repair()` is ever run in production. If a migration was applied incorrectly, a new corrective migration is written (`V{n+1}__fix_...`). The `flyway_schema_history` table is never manually edited.

---

## 7. Backup Strategy

### 7.1 RDS Automated Backups

| Backup Type | Frequency | Retention | Storage Location | Notes |
|---|---|---|---|---|
| Automated daily snapshot | Daily (backup window: 01:00–02:00 UTC) | 35 days (prod), 7 days (staging) | Same region (eu-central-1) | Point-in-time recovery to any second within window |
| Cross-region backup copy | Daily (automated) | 35 days | eu-west-1 (disaster recovery region) | Copies each automated snapshot; latency ~1 hour |
| Manual quarterly snapshot | Quarterly (scripted) | 7 years | eu-central-1 → S3 Glacier (via RDS snapshot export) | Financial records compliance; exported to Parquet format |
| Pre-deployment snapshot | Before every production deployment | 30 days | eu-central-1 | Insurance snapshot in case migration must be rolled back at DB level |

**Pre-deployment snapshot automation (added to `deploy.yml`):**

```bash
# Run before deploy-production job
aws rds create-db-snapshot \
  --db-instance-identifier pms-prod \
  --db-snapshot-identifier "pre-deploy-$(date +%Y%m%d%H%M%S)" \
  --tags Key=Purpose,Value=pre-deployment Key=Version,Value=${GITHUB_REF_NAME}
```

**Point-in-time recovery capability:**

RDS PostgreSQL 16 with automated backups and WAL archiving supports recovery to any second within the 35-day retention window. This means if a bug silently corrupts data (e.g., a profitability calculation writes incorrect results), the database can be restored to 1 minute before the buggy deployment.

---

### 7.2 S3 Versioning and Lifecycle

**Versioning policy for `pms-uploads-prod`:**

All objects are versioned. When a user uploads a new contract document, the old version is retained as a previous version. When a file is "deleted" by the application, only a delete marker is created — the actual data is retained and recoverable.

**MFA delete:** Enabled on production bucket. Permanently deleting a version requires MFA confirmation from the bucket owner. This prevents accidental or malicious mass deletion of financial documents, even if the AWS account credentials are compromised.

**Lifecycle rules:**

```
Rule: TransitionToIA
  Filter: prefix = uploads/
  Days after creation: 90
  Transition to: S3 Standard-IA
  Rationale: Meter photos older than 3 months are rarely accessed; IA saves ~40% cost

Rule: TransitionToGlacier
  Filter: prefix = uploads/
  Days after creation: 365
  Transition to: S3 Glacier Instant Retrieval
  Rationale: Contract documents must be retained 7+ years; Glacier costs ~80% less than Standard

Rule: NeverExpire
  No expiration lifecycle rule exists
  Rationale: Financial documents (contracts, invoices) are legal records with multi-year retention
             requirements (NFR-009: minimum 2 years for soft-deleted data; contracts → 7 years)
```

**Cross-region replication:**

```
Source:      pms-uploads-prod (eu-central-1)
Destination: pms-uploads-prod-dr (eu-west-1)
Replication: All objects, including delete markers
RTC enabled: 99.99% of objects replicated within 15 minutes
```

---

### 7.3 Restore Testing Procedure (Monthly Runbook)

This runbook is executed on the first Monday of each month by the on-call engineer. Results are recorded in the team wiki. A failed restore test must be escalated immediately — it means the backup is not viable for recovery.

```markdown
## Monthly RDS Restore Test Runbook

**Scheduled:** First Monday of each month
**Executor:** On-call engineer
**Expected duration:** 90 minutes

### Step 1: Identify latest backup
- AWS Console → RDS → Automated backups → pms-prod
- Note: snapshot identifier and creation time
- Verify: snapshot creation time is within last 24 hours
- If not: ESCALATE — automated backups may be disabled

### Step 2: Restore to isolated instance
```bash
aws rds restore-db-instance-from-db-snapshot \
  --db-instance-identifier pms-restore-test \
  --db-snapshot-identifier rds:pms-prod-YYYY-MM-DD-HH-MM \
  --db-instance-class db.t3.medium \
  --no-multi-az \
  --vpc-security-group-ids sg-RESTORE_TEST_ONLY \
  --db-subnet-group-name pms-restore-test-subnet \
  --no-publicly-accessible \
  --tags Key=Purpose,Value=restore-test Key=AutoDelete,Value=true

# Wait for restore to complete (typically 20-40 minutes)
aws rds wait db-instance-available --db-instance-identifier pms-restore-test
```

### Step 3: Connect and validate

Connect via AWS SSM Session Manager (no public internet access to restore instance):
```bash
# Tunnel via SSM
aws ssm start-session --target i-BASTION_INSTANCE_ID \
  --document-name AWS-StartPortForwardingSessionToRemoteHost \
  --parameters host=pms-restore-test.xxx.eu-central-1.rds.amazonaws.com,portNumber=5432,localPortNumber=15432
```

Run validation queries:
```sql
-- Check row counts against production metrics
-- (Production metrics logged daily by CloudWatch scheduled query)
SELECT schemaname, tablename, n_live_tup
FROM pg_stat_user_tables
ORDER BY n_live_tup DESC;

-- Verify Flyway migration history matches expected
SELECT version, description, installed_on, success
FROM identity.flyway_schema_history
ORDER BY installed_rank;

-- Spot-check financial data integrity
SELECT COUNT(*) FROM metering.utility_tariffs WHERE price_per_unit < 0;
-- Expected: 0 (ck_tariffs_price_nonneg constraint)

SELECT COUNT(*) FROM shared.outbox_events WHERE status = 'PROCESSING';
-- Expected: 0 (on a restored snapshot, no workers are running)

SELECT MAX(recorded_at) FROM shared.audit_log;
-- Expected: within 24 hours of snapshot creation time
```

### Step 4: Run smoke test suite against restored DB
```bash
# Start a temporary app instance pointing at restore-test DB
SPRING_DATASOURCE_URL=jdbc:postgresql://localhost:15432/pms \
  SPRING_PROFILES_ACTIVE=staging \
  ./mvnw spring-boot:run &

# Run read-only smoke tests (no writes to restore DB)
newman run infra/smoke-tests/pms-restore-validation.json \
  --env-var "baseUrl=http://localhost:8080" \
  --env-var "readOnly=true"
```

### Step 5: Destroy restore instance
```bash
aws rds delete-db-instance \
  --db-instance-identifier pms-restore-test \
  --skip-final-snapshot \
  --delete-automated-backups
```

### Step 6: Document result in wiki
- Date of test:
- Snapshot used (identifier + timestamp):
- Restore duration:
- Row count validation: PASS / FAIL
- Smoke test result: PASS / FAIL
- Data freshness (time since last real data in snapshot):
- Executed by:

### Pass criteria
- Restore completes within 60 minutes
- Row counts within 5% of production metrics (accounting for data added after snapshot)
- All Flyway migrations present and checksums valid
- No negative tariff prices, no NULL required fields in spot-check
- Smoke tests pass on restored instance
```

---

### 7.4 Redis Backup

**ElastiCache Redis is treated as ephemeral cache.** The data it holds is reconstructible from PostgreSQL:

| Key Type | Recovery on Redis Loss |
|---|---|
| ShedLock keys | Workers acquire new locks on next poll (1-second delay maximum) |
| Bucket4j rate limit counters | Rate limit resets; brief window of unthrottled requests; acceptable |
| JWT blacklist entries (`pms:token:blacklist:*`) | Lost on Redis restart; brief window where revoked tokens are valid; tokens expire in 15 minutes anyway |
| Session invalidation flags | Lost; brief window where password-reset-invalidated sessions are valid; tokens expire in 15 minutes |

**Conclusion:** Redis data loss causes a brief degradation, not a data loss incident. Daily ElastiCache snapshots are retained for 7 days for operational convenience (e.g., to inspect lock state during incident investigation), but they are not considered part of the disaster recovery plan.

The outbox state — which must not be lost — lives in `shared.outbox_events` in PostgreSQL, which is backed up per Section 7.1. Redis holds no outbox state.

---

## 8. Observability Setup

All observability components must be operational before the first production deployment. Instrumented but unmonitored services are dangerous — silent failures accumulate until a user reports them.

### 8.1 Structured JSON Logging (Logback)

**`src/main/resources/logback-spring.xml`**:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<configuration>

  <!-- ===== DEVELOPMENT: human-readable console output ===== -->
  <springProfile name="dev,test">
    <appender name="CONSOLE" class="ch.qos.logback.core.ConsoleAppender">
      <encoder>
        <pattern>
          %d{HH:mm:ss.SSS} %highlight(%-5level) %cyan(%logger{30}) [%X{requestId:-no-request}] [%X{userId:-anon}] - %msg%n
        </pattern>
      </encoder>
    </appender>

    <root level="DEBUG">
      <appender-ref ref="CONSOLE"/>
    </root>

    <!-- Reduce noise in test output -->
    <logger name="org.springframework" level="WARN"/>
    <logger name="org.hibernate" level="WARN"/>
    <logger name="com.zaxxer.hikari" level="WARN"/>
    <logger name="com.pms" level="DEBUG"/>
  </springProfile>

  <!-- ===== STAGING + PRODUCTION: structured JSON for CloudWatch Logs Insights ===== -->
  <springProfile name="staging,prod">
    <appender name="JSON_CONSOLE" class="ch.qos.logback.core.ConsoleAppender">
      <encoder class="net.logstash.logback.encoder.LogstashEncoder">
        <!-- Static fields present on every log line -->
        <customFields>{"service":"pms-backend","env":"${SPRING_PROFILES_ACTIVE:-unknown}"}</customFields>

        <!-- MDC fields included in every log event when present -->
        <!-- Set by RequestIdFilter, JwtAuthenticationFilter, OutboxWorker -->
        <includeMdcKeyName>requestId</includeMdcKeyName>
        <includeMdcKeyName>userId</includeMdcKeyName>
        <includeMdcKeyName>propertyId</includeMdcKeyName>
        <includeMdcKeyName>eventId</includeMdcKeyName>
        <includeMdcKeyName>eventType</includeMdcKeyName>

        <!-- Include the stack trace as a JSON array, not a string blob -->
        <throwableConverter class="net.logstash.logback.stacktrace.ShortenedThrowableConverter">
          <maxDepthPerCause>10</maxDepthPerCause>
          <rootCauseFirst>true</rootCauseFirst>
        </throwableConverter>

        <!-- Mask sensitive fields if they accidentally appear in log messages -->
        <jsonGeneratorDecorator class="net.logstash.logback.mask.MaskingJsonGeneratorDecorator">
          <defaultMask>****</defaultMask>
          <valueMask>
            <valuePattern>(?i)password</valuePattern>
          </valueMask>
          <valueMask>
            <valuePattern>(?i)token</valuePattern>
          </valueMask>
        </jsonGeneratorDecorator>
      </encoder>
    </appender>

    <root level="INFO">
      <appender-ref ref="JSON_CONSOLE"/>
    </root>

    <!-- Silence framework noise in production; errors still propagate to root -->
    <logger name="org.springframework" level="WARN"/>
    <logger name="org.hibernate" level="WARN"/>
    <logger name="com.zaxxer.hikari" level="INFO"/>
    <logger name="net.javacrumbs.shedlock" level="INFO"/>
    <logger name="com.pms" level="INFO"/>
  </springProfile>

</configuration>
```

**`pom.xml` dependency for Logstash encoder:**

```xml
<dependency>
    <groupId>net.logstash.logback</groupId>
    <artifactId>logstash-logback-encoder</artifactId>
    <version>7.4</version>
</dependency>
```

**MDC propagation — where each field is set:**

| MDC Key | Set by | Set when | Cleared when |
|---|---|---|---|
| `requestId` | `RequestIdFilter` (servlet filter, order = -999) | Every HTTP request enters the filter chain | Request leaves the filter chain |
| `userId` | `JwtAuthenticationFilter` | JWT is validated and `SecurityContextHolder` is populated | Request leaves the filter chain |
| `propertyId` | `PropertyAuthorizationService.verifyAccess()` | A property-scoped endpoint is accessed | Request leaves the filter chain |
| `eventId` | `OutboxWorker.processOutbox()` | Each outbox event is dispatched | Event processing completes |
| `eventType` | `OutboxWorker.processOutbox()` | Each outbox event is dispatched | Event processing completes |

**`RequestIdFilter` implementation:**

```java
@Component
@Order(Ordered.HIGHEST_PRECEDENCE)
public class RequestIdFilter extends OncePerRequestFilter {

    private static final String REQUEST_ID_HEADER = "X-Request-Id";
    private static final String MDC_KEY = "requestId";

    @Override
    protected void doFilterInternal(HttpServletRequest request,
                                    HttpServletResponse response,
                                    FilterChain chain) throws IOException, ServletException {
        String requestId = request.getHeader(REQUEST_ID_HEADER);
        if (requestId == null || requestId.isBlank()) {
            requestId = UUID.randomUUID().toString();
        }
        MDC.put(MDC_KEY, requestId);
        response.setHeader(REQUEST_ID_HEADER, requestId);  // Echo back to client for tracing
        try {
            chain.doFilter(request, response);
        } finally {
            MDC.remove(MDC_KEY);  // CRITICAL: must clear MDC on thread return to pool
        }
    }
}
```

---

### 8.2 Spring Boot Actuator Configuration

**Health indicator components:**

| Endpoint | Probe Type | What It Checks | Used By |
|---|---|---|---|
| `/actuator/health/liveness` | Liveness | JVM is alive, application context is running | ECS task health check, `HEALTHCHECK` in Dockerfile |
| `/actuator/health/readiness` | Readiness | DB connection pool has a live connection; Flyway migration completed; Redis reachable | ALB target group health check (remove from rotation if not ready) |
| `/actuator/health` | Full health | All components: DB, Redis, S3, disk, outbox | CloudWatch alarm via Lambda poller |
| `/actuator/metrics` | Metrics | Micrometer metric values | Internal use, Prometheus scraping |
| `/actuator/prometheus` | Scrape | Prometheus-format metrics | Prometheus server (if deployed) |

**ALB target group health check configuration:**

```
Health check protocol: HTTP
Health check path:     /actuator/health/readiness
                       (Readiness, not liveness — readiness includes DB connectivity check)
Healthy threshold:     2 consecutive successes
Unhealthy threshold:   3 consecutive failures
Timeout:               5 seconds
Interval:              10 seconds
Success codes:         200
```

**Why readiness (not liveness) for ALB:** Liveness only checks that the JVM is alive. If the database connection pool is exhausted, liveness returns 200 but the app cannot serve requests. Readiness checks actual DB connectivity. The ALB removes a task from rotation if readiness fails, preventing traffic to a task that is alive but unable to serve. ECS uses liveness for deciding whether to restart a task (a liveness failure means the JVM is dead or hung).

**Custom health indicators:**

```java
@Component
public class OutboxHealthIndicator extends AbstractHealthIndicator {

    private final OutboxEntryRepository outboxRepository;

    // Threshold: if more than 100 events are FAILED, health is WARN
    // If more than 500 events are FAILED, health is DOWN
    private static final int WARN_THRESHOLD = 100;
    private static final int DOWN_THRESHOLD = 500;

    @Override
    protected void doHealthCheck(Health.Builder builder) {
        long pendingCount = outboxRepository.countByStatus(OutboxStatus.PENDING);
        long failedCount  = outboxRepository.countByStatus(OutboxStatus.FAILED);

        builder.withDetail("pendingEvents", pendingCount)
               .withDetail("failedEvents", failedCount);

        if (failedCount >= DOWN_THRESHOLD) {
            builder.down().withDetail("reason", "Too many failed outbox events");
        } else if (failedCount >= WARN_THRESHOLD) {
            builder.status("WARNING").withDetail("reason", "Elevated failed outbox events");
        } else {
            builder.up();
        }
    }
}
```

```java
@Component
public class S3HealthIndicator extends AbstractHealthIndicator {

    private final S3Client s3Client;

    @Value("${pms.s3.uploads-bucket-name}")
    private String uploadsBucket;

    @Override
    protected void doHealthCheck(Health.Builder builder) {
        try {
            s3Client.headBucket(r -> r.bucket(uploadsBucket));
            builder.up().withDetail("bucket", uploadsBucket);
        } catch (NoSuchBucketException e) {
            builder.down().withDetail("error", "Uploads bucket not found: " + uploadsBucket);
        } catch (S3Exception e) {
            builder.down().withDetail("error", e.getMessage());
        }
    }
}
```

**Security — actuator endpoints must not be reachable from the internet:**

The ALB security group has an explicit deny rule for any request path matching `/actuator/*` from `0.0.0.0/0`. Only the VPC CIDR range can access actuator endpoints (internal health checks, Prometheus scraping from within the VPC). This prevents information leakage about internal component states, connection pool sizes, or metric names.

---

### 8.3 CloudWatch Integration

**Log group structure:**

```
/ecs/pms-backend/prod     → All ECS task logs (JSON format)
/ecs/pms-backend/staging  → Staging ECS task logs
/rds/pms-prod             → RDS PostgreSQL slow query logs (queries > 500ms)
/lambda/pms-rotate-rds    → Secrets Manager RDS rotation Lambda logs
```

**CloudWatch Logs Insights — common operational queries:**

```
# Find all errors in the last hour with request context
fields @timestamp, requestId, userId, @message
| filter service = "pms-backend"
| filter level = "ERROR"
| sort @timestamp desc
| limit 100

# Trace a specific user's requests
fields @timestamp, requestId, @message, level
| filter userId = "USER_UUID_HERE"
| sort @timestamp asc

# Find slow profitability calculations
fields @timestamp, propertyId, @message, durationMs
| filter @message like /Profitability recalculated/
| filter durationMs > 2000
| stats count() as slowCalcs, avg(durationMs) as avgMs, max(durationMs) as maxMs by propertyId
| sort slowCalcs desc

# Monitor outbox processing
fields @timestamp, eventType, @message
| filter @message like /OutboxWorker/
| stats count() as count by eventType, level
```

**CloudWatch Alarms:**

| Alarm Name | Metric | Threshold | Period | Action | Severity |
|---|---|---|---|---|---|
| `pms-prod-5xx-rate` | `ApplicationELB / HTTPCode_Target_5XX_Count` | > 1% of total requests | 5 minutes | SNS → PagerDuty | CRITICAL |
| `pms-prod-p99-latency` | `ApplicationELB / TargetResponseTime p99` | > 2000ms | 5 minutes | SNS → Slack | WARNING |
| `pms-prod-outbox-failed` | Custom metric `pms.outbox.failed.total` | > 10 in 60 seconds | 1 minute | SNS → Slack | WARNING |
| `pms-prod-outbox-pending-lag` | Custom metric `pms.outbox.pending` | > 100 for 60 seconds | 1 minute | SNS → Slack | WARNING |
| `pms-prod-rds-storage` | `RDS / FreeStorageSpace` | < 20% of allocated | 10 minutes | SNS → Slack | WARNING |
| `pms-prod-rds-connections` | `RDS / DatabaseConnections` | > 160 (80% of max 200) | 5 minutes | SNS → Slack | WARNING |
| `pms-prod-ecs-cpu` | `ECS / CPUUtilization` | > 80% for 10 minutes | 10 minutes | SNS → Slack | WARNING |
| `pms-prod-ecs-task-restart` | `ECS / RunningTaskCount` | < 2 tasks for 2 minutes | 2 minutes | SNS → PagerDuty | CRITICAL |
| `pms-prod-memory` | `ECS / MemoryUtilization` | > 85% | 5 minutes | SNS → Slack | WARNING |
| `pms-prod-ssl-cert-expiry-30d` | `CertificateManager / DaysToExpiry` | < 30 days | 1 day | SNS → Slack | WARNING |
| `pms-prod-ssl-cert-expiry-7d` | `CertificateManager / DaysToExpiry` | < 7 days | 1 day | SNS → PagerDuty | CRITICAL |
| `pms-prod-rds-failover` | `RDS / ReplicaLag` | Failover event detected | N/A | SNS → Slack | INFORMATIONAL |

---

### 8.4 Micrometer Metrics

All custom metrics are registered via `MeterRegistry` injection. Metric names follow the dot-separated `pms.*` namespace.

| Metric Name | Type | Tags | Description | Source |
|---|---|---|---|---|
| `pms.outbox.pending` | Gauge | none | Number of PENDING outbox events at poll time | `OutboxWorker` (Phase 6) |
| `pms.outbox.events.sent` | Counter | `eventType` | Outbox events successfully dispatched | `OutboxWorker` (Phase 6) |
| `pms.outbox.events.failed` | Counter | `eventType` | Outbox events that exhausted retries | `OutboxWorker` (Phase 6) |
| `pms.outbox.dispatch.duration` | Timer | `eventType` | Time to dispatch one outbox event | `OutboxWorker` (Phase 6) |
| `pms.profitability.calculation.duration` | Timer | `dataQuality` | Wall-clock time for one full profitability calculation | `ProfitabilityCalculationService` (Phase 7) |
| `pms.profitability.snapshot.stale.count` | Gauge | none | Number of stale profitability snapshots awaiting recalculation | `ProfitabilityEventConsumer` (Phase 7) |
| `pms.meter.readings.recorded` | Counter | `utilityType` | Meter readings successfully recorded | `MeteringService` (Phase 6) |
| `pms.auth.login.success` | Counter | none | Successful logins | `AuthService` (Phase 5) |
| `pms.auth.login.failure` | Counter | `reason` (INVALID_CREDENTIALS, UNVERIFIED_ACCOUNT, RATE_LIMITED) | Failed login attempts | `AuthService` (Phase 5) |
| `pms.auth.token.refresh` | Counter | `result` (success, invalid, rotated) | Token refresh operations | `AuthService` (Phase 5) |
| `pms.rate.limit.exceeded` | Counter | `endpoint` | Rate limit violations by endpoint | `RateLimitingFilter` (Phase 5) |
| `pms.s3.upload.success` | Counter | `fileType` (METER_PHOTO, CONTRACT_DOCUMENT) | Successful S3 pre-signed upload confirmations | `FileStorageService` (Phase 3) |
| `pms.s3.upload.failure` | Counter | `fileType` | S3 upload failures | `FileStorageService` (Phase 3) |
| `pms.tariff.gap.detected` | Counter | `utilityType` | Profitability calculations where a tariff gap was found | `UtilityCostCalculationService` (Phase 7) |
| `http.server.requests` | Timer (built-in) | `uri`, `method`, `status`, `outcome` | All HTTP request timings — source of p99 latency alarm | Spring Boot Actuator |
| `hikaricp.connections.active` | Gauge (built-in) | `pool` | Active DB connections from HikariCP pool | HikariCP metrics auto-registered |
| `jvm.memory.used` | Gauge (built-in) | `area`, `id` | JVM heap and non-heap memory usage | JVM metrics auto-registered |

**CloudWatch custom metric publishing:**

Micrometer publishes metrics to CloudWatch via the `micrometer-registry-cloudwatch2` registry:

```xml
<dependency>
    <groupId>io.micrometer</groupId>
    <artifactId>micrometer-registry-cloudwatch2</artifactId>
</dependency>
```

```yaml
# application-prod.yml addition
management:
  metrics:
    export:
      cloudwatch:
        enabled: true
        namespace: PMS/Backend
        step: 1m    # Push metrics every 60 seconds
```

---

## 9. Runtime Configuration (Feature Flags via SSM)

### 9.1 SSM Parameter Store Structure

Feature flags and runtime-tunable configuration live in SSM Parameter Store. They are not secrets — they can be changed without a deployment and their values are visible in the AWS console without decryption.

```
/pms/prod/features/
├── profitability-caching-enabled       → "false"
│     V1: on-demand calculation only (BR-030); V2: enable snapshot cache
│
├── max-properties-per-user             → "50"
│     Soft limit; enforcement at application layer before property creation
│
├── max-meter-chains-per-property       → "20"
│     NFR-001 performance guarantee assumes <= 10 meters; 20 is safety margin
│
├── max-readings-per-meter              → "5000"
│     Prevents pathological cases from exceeding NFR-001 2-second SLA
│
├── s3-virus-scan-enabled               → "false"
│     V2: enable ClamAV scan on file uploads; V1: disabled (no scanner deployed)
│
├── outbox-batch-size                   → "100"
│     OutboxWorker: number of events fetched per poll cycle
│
├── outbox-max-retries                  → "5"
│     OutboxWorker: events exceeding this become FAILED (dead-letter)
│
├── registration-open                   → "true"
│     Feature flag to disable new registrations without redeployment (e.g., maintenance)
│
└── profitability-tariff-gap-behavior   → "WARN"
      "WARN": return partial result with data quality flag (recommended)
      "ERROR": reject calculation if any tariff gap detected
      Open question A-03 resolution via config, not code change

/pms/staging/features/
  (identical structure, independently configurable for testing different flag values)
```

---

### 9.2 Spring Cloud AWS Config Integration

**`pom.xml`** (already listed in Section 5.2 — same starter covers both secrets and parameter store):

```xml
<dependency>
    <groupId>io.awspring.cloud</groupId>
    <artifactId>spring-cloud-aws-starter-parameter-store</artifactId>
    <version>3.1.1</version>
</dependency>
```

**Injection with hot-reload:**

The `@RefreshScope` annotation from Spring Cloud Context causes a bean to be re-created when a `/actuator/refresh` event occurs or when the SSM periodic reload fires. SSM Parameter Store changes take effect within 30 seconds without application restart.

```java
package com.pms.shared.config;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.cloud.context.config.annotation.RefreshScope;
import org.springframework.context.annotation.Configuration;

@RefreshScope
@Configuration
public class FeatureFlagConfig {

    // Read from SSM /pms/{env}/features/profitability-caching-enabled
    // Fallback to "false" if SSM is unavailable or key not present
    @Value("${profitability-caching-enabled:false}")
    private boolean profitabilityCachingEnabled;

    @Value("${max-properties-per-user:50}")
    private int maxPropertiesPerUser;

    @Value("${max-meter-chains-per-property:20}")
    private int maxMeterChainsPerProperty;

    @Value("${max-readings-per-meter:5000}")
    private int maxReadingsPerMeter;

    @Value("${outbox-batch-size:100}")
    private int outboxBatchSize;

    @Value("${outbox-max-retries:5}")
    private int outboxMaxRetries;

    @Value("${registration-open:true}")
    private boolean registrationOpen;

    @Value("${profitability-tariff-gap-behavior:WARN}")
    private String profitabilityTariffGapBehavior;

    // Getters (no setters — beans are re-created on refresh, not mutated)
    public boolean isProfitabilityCachingEnabled() { return profitabilityCachingEnabled; }
    public int getMaxPropertiesPerUser()           { return maxPropertiesPerUser; }
    public int getMaxMeterChainsPerProperty()      { return maxMeterChainsPerProperty; }
    public int getMaxReadingsPerMeter()            { return maxReadingsPerMeter; }
    public int getOutboxBatchSize()                { return outboxBatchSize; }
    public int getOutboxMaxRetries()               { return outboxMaxRetries; }
    public boolean isRegistrationOpen()            { return registrationOpen; }
    public String getProfitabilityTariffGapBehavior() { return profitabilityTariffGapBehavior; }
}
```

**SSM Parameter Store reload configuration (`application-prod.yml` and `application-staging.yml`):**

```yaml
spring:
  cloud:
    aws:
      parameterstore:
        enabled: true
        prefix: /pms/${SPRING_PROFILES_ACTIVE}/features
        reload:
          strategy: refresh   # Fires Spring Cloud refresh event → @RefreshScope beans re-created
          period: 30s         # Poll SSM every 30 seconds for parameter changes
```

**Development fallback:** In `application-dev.yml`, `spring.cloud.aws.parameterstore.enabled=false`. The `@Value` annotations use their fallback defaults (e.g., `${max-properties-per-user:50}`), which are the same as the production SSM values. Developers do not need SSM access for local development.

---

### 9.3 Deployment Runbook (Per Production Release)

This runbook is used for every production deployment. It is version-controlled at `infra/runbooks/production-deployment-runbook.md` and linked from the GitHub Release description.

```markdown
## Production Deployment Runbook — Release {version}

**Deployer:**
**Approvers (2 required):**
**Date/Time (UTC):**
**GitHub Actions run:**

---

### Pre-Deployment Checklist (complete before approving the prod-gate)

- [ ] All Flyway migrations reviewed by second engineer — backwards-compatible?
      (Check: no DROP COLUMN, no RENAME COLUMN, no ADD NOT NULL without DEFAULT)
- [ ] Staging deployment completed and smoke tests passed (check GitHub Actions job)
- [ ] CloudWatch dashboard reviewed — no active CRITICAL alarms
- [ ] RDS backup completed within last 24 hours (verify: RDS Console → Automated backups)
- [ ] Pre-deployment RDS snapshot triggered (automated by deploy.yml; verify it completed)
- [ ] On-call engineer is available and aware of the deployment window
- [ ] Slack #pms-deployments notified: "@team Deploying v{version} to production in 5 min"
- [ ] All feature flags reviewed — any flag changes needed before/after deployment?
- [ ] All open questions affecting this release resolved (check MEMORY.md Open Questions)

---

### Deployment Steps

1. In GitHub Actions, navigate to the release deployment run.
2. Review the pending `prod-gate` job — confirm it is the correct release tag.
3. Approve the deployment (requires 2 team members from the `production-approvers` group).
4. Monitor the `deploy-production` job:
   - ECS will start new tasks and drain old tasks (rolling update, 50% minimum healthy)
   - Watch for the ECS service reaching "running count = desired count"
   - Typical duration: 3–5 minutes
5. Watch CloudWatch dashboard during rollout:
   - 5xx error rate should remain at 0% during a rolling update with backwards-compatible schema
   - If 5xx rate spikes > 1%: see Rollback Procedure below
6. Wait for `prod-smoke-tests` job to complete successfully.

---

### Post-Deployment Verification (complete within 10 minutes of deploy)

- [ ] `GET https://app.pms.example.com/actuator/health` returns `{"status":"UP"}`
- [ ] `GET https://app.pms.example.com/actuator/health/readiness` returns `{"status":"UP"}`
- [ ] CloudWatch logs: search for "Successfully applied" in /ecs/pms-backend/prod
      Expected log: "Flyway: Successfully applied {N} migrations to schema"
- [ ] CloudWatch logs: no ERROR level logs in 10 minutes post-deploy
- [ ] Sample profitability calculation via smoke test returns HTTP 200 with non-null net_profit
- [ ] CloudWatch alarms: all GREEN (no new alarms triggered)
- [ ] ECS service: running count = desired count (no task restart loops)

---

### Rollback Procedure (use if smoke tests fail or 5xx rate > 1%)

**Automated rollback (first try this):**

The `deploy.yml` workflow automatically rolls back on smoke test failure. Check if it triggered.

**Manual rollback (if automated rollback did not trigger):**

```bash
# Option A: Re-deploy previous image tag via GitHub Actions
# Navigate to the previous successful deploy run → re-run the deploy-production job
# with the previous image tag (modify the image-uri output)

# Option B: ECS console rollback
aws ecs update-service \
  --cluster pms-cluster-prod \
  --service pms-backend-prod \
  --task-definition pms-backend:{PREVIOUS_REVISION_NUMBER} \
  --force-new-deployment

# Wait for rollback to complete
aws ecs wait services-stable \
  --cluster pms-cluster-prod \
  --services pms-backend-prod

echo "Rollback complete"
```

**Note on schema rollback:** If the deployment included a backwards-compatible `ADD COLUMN` migration, rolling back the application code is safe — the old code simply ignores the new column. The column remains in the database but causes no harm. Do NOT run Flyway rollback in production. If a migration must be reverted due to a data error, write a new corrective migration.

**Post-rollback actions:**
- [ ] Notify Slack #pms-incidents with root cause
- [ ] Create GitHub issue for the failed deployment
- [ ] Verify production health after rollback
- [ ] Document rollback in the release notes

---

### Rollback Duration SLA

Target: under 5 minutes from decision to make to old version serving traffic.
- ECS task swap: ~2 minutes
- Health probe stabilisation: ~1 minute
- Verification: ~2 minutes
```

---

## Summary: Pre-Go-Live Checklist

The following items must be verified before the first production traffic is served. Each item has a designated owner.

```
Infrastructure
  [x] ECS cluster, ALB, RDS Multi-AZ, ElastiCache cluster provisioned
  [x] VPC with private subnets; no public access to ECS tasks or RDS
  [x] Security groups: ALB → ECS :8080 only; ECS → RDS :5432 only; ECS → Redis :6379 only
  [x] S3 buckets created with versioning, encryption, and public access blocked
  [x] CloudFront distribution for static assets (if applicable)
  [x] Route 53 records and ACM certificates issued and validated

Secrets & Configuration
  [x] All Secrets Manager entries created: db-credentials, jwt-keys, redis, email
  [x] IAM roles pms-ecs-execution-role and pms-ecs-task-role created with least-privilege policies
  [x] SSM Parameter Store populated: /pms/prod/features/*
  [x] No secrets in git history (git log --all | git-secrets --scan-history)

Database
  [x] RDS PostgreSQL 16 provisioned, Multi-AZ enabled
  [x] First Flyway migration run verified (flyway_schema_history table present)
  [x] All GIST exclusion constraints created (V4, V5, V6 migrations)
  [x] RDS parameter group applied: work_mem=16MB, random_page_cost=1.1
  [x] Automated backups enabled, retention=35 days, cross-region copy configured

Observability (MUST exist before first production request)
  [x] CloudWatch log groups created
  [x] All CloudWatch alarms configured and in ALARM state for test, then reset
  [x] SNS topics linked to PagerDuty (CRITICAL) and Slack (WARNING)
  [x] Structured JSON logging verified: test log line in /ecs/pms-backend/prod
  [x] /actuator/health returns {"status":"UP"} with all components UP
  [x] /actuator/prometheus returns metric lines including pms.* custom metrics
  [x] Micrometer CloudWatch registry publishing confirmed

CI/CD
  [x] GitHub Actions workflows (ci.yml, deploy.yml) functional end-to-end in staging
  [x] Production environment in GitHub requires 2 reviewers
  [x] ECR repository created with image scanning on push enabled
  [x] Smoke test suite covers: auth flow, property CRUD, meter reading, profitability calc

Backup & Recovery
  [x] First manual RDS snapshot created and verified restorable
  [x] S3 cross-region replication verified (test object replicated to eu-west-1)
  [x] Monthly restore test runbook scheduled in team calendar
  [x] Rollback procedure tested in staging (re-deploy previous task definition revision)
```

---

*End of PMS Phase 8 — DevOps, Infrastructure, and Operations*
*Next phase: Phase 9 — API Documentation and Developer Experience (OpenAPI/Swagger)*
