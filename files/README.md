# 🏢 Property Management System — Agency Agents

A complete multi-agent engineering team for designing a production-ready Property Management System, built using the [agency-agents](https://github.com/msitarzewski/agency-agents) format for Claude Code.

---

## 🤖 Agents in This Package

| Agent File | Role | Phase | Activate When |
|------------|------|-------|---------------|
| `pms-problem-analyst.md` | Problem Analyst | 1 | FIRST — before any architecture |
| `pms-software-architect.md` | Software Architect (DDD) | 2 | After Problem Analyst |
| `pms-backend-architect.md` | Backend Architect | 3 | After Software Architect |
| `pms-database-optimizer.md` | Database Optimizer | 4 | After Backend Architect |
| `pms-security-engineer.md` | Security Engineer | 5 | After Database Optimizer |
| `pms-event-driven-designer.md` | Event-Driven Metering Designer | 6 | After Security Engineer |
| `pms-financial-calculator.md` | Financial Calculation Model | 7 | After Event-Driven Designer |
| `pms-devops-automator.md` | DevOps Automator | 8 | After Financial Calculator |
| `pms-sre.md` | Site Reliability Engineer | 9 | After DevOps Automator |
| `pms-code-reviewer.md` | Code Reviewer | 10 | After SRE |
| `pms-architecture-consolidator.md` | Architecture Consolidator | 11 | LAST — after all agents |

---

## ⚡ Installation

### Option 1: Claude Code (Recommended)

```bash
# Clone this repo (or download the engineering/ folder)
git clone <this-repo>

# Copy all PMS agents to Claude Code agents directory
cp property-mgmt-agents/engineering/pms-*.md ~/.claude/agents/

# Verify installation
ls ~/.claude/agents/pms-*
```

Then activate agents in your Claude Code session by name.

### Option 2: Cursor

```bash
cp property-mgmt-agents/engineering/pms-*.md .cursor/rules/
```

Reference in Cursor: `Use the @pms-problem-analyst rules for this task`

### Option 3: GitHub Copilot

```bash
cp property-mgmt-agents/engineering/pms-*.md .github/agents/
```

---

## 🚀 How to Run the Full Analysis

### Recommended: Run all phases sequentially in Claude Code

Open Claude Code in your project directory, then run the phases in order. Each agent builds on the previous one.

---

**Phase 1 — Problem Analyst**
```
Activate the PMS Problem Analyst agent.

Analyze the Property Management System requirements below and produce the full Phase 1 output.

Business requirements:
- PROPERTY MANAGEMENT: add property, remove property, manage property details
- METER MANAGEMENT: add meters to a property, replace meters after lifecycle ends, preserve full meter history, store meter readings, attach a photo to each meter reading, calculate consumption correctly even when the meter was replaced or utility/media prices changed over time
- FIXED COSTS: add fixed costs to a property, support historical changes of fixed costs over time
- TENANT MANAGEMENT: add tenants, remove tenants, assign multiple tenants to one property, preserve tenant occupancy history
- CONTRACTS: store/upload contract related to tenant/user, contract start date, contract end date, contract financial amounts, use contract and meter readings to calculate profitability of a property
- EQUIPMENT: add and manage equipment belonging to a property
- PROFITABILITY: calculate profit per property, include meter consumption, include changing utility tariffs, include fixed costs, include contract income, calculations must remain historically correct
- ACCESS CONTROL: logged-in USER can access only properties created/owned by that user; ADMIN can access all properties
- AUTHENTICATION: registration, login, forgot password/password reset, JWT-based authentication
- TECHNICAL: target architecture is microservices; first implementation is modular monolith prepared for future microservice split
```

---

**Phase 2 — Software Architect (DDD)**
```
Activate the PMS Software Architect agent.

Using the Problem Analyst output above, perform a full DDD analysis of the Property Management System. Produce all deliverables including bounded contexts, aggregates, ubiquitous language, domain events, repositories, context map, and aggregate invariants. Pay special attention to: Meter, MeterReplacement, MeterReading, UtilityTariff, and the historical consistency requirements.
```

---

**Phase 3 — Backend Architect**
```
Activate the PMS Backend Architect agent.

Using the Problem Analyst and Software Architect outputs above, design the complete backend architecture for the Property Management System V1 (modular monolith). Cover: technology stack decision, all module boundaries and interfaces, full API endpoint list, file storage strategy for meter photos and contracts, transaction boundaries, and the migration path to microservices.
```

---

**Phase 4 — Database Optimizer**
```
Activate the PMS Database Optimizer agent.

Using all previous agent outputs, design the complete PostgreSQL schema for the Property Management System. Cover every table from the minimum required set: users, roles, properties, property_user_access, meters, meter_replacements, meter_readings, reading_photos, utility_tariffs, fixed_costs, tenants, tenant_occupancy_periods, contracts, contract_documents, equipment, password_reset_tokens, refresh_tokens, outbox_events, profitability_snapshots, audit_log. Include full columns, constraints, indexes, ERD in text, and ERD in Mermaid.
```

---

**Phase 5 — Security Engineer**
```
Activate the PMS Security Engineer agent.

Using all previous agent outputs, design the complete security model. Cover: full authentication flow (registration, email verification, login, refresh, logout), authorization model (USER vs ADMIN, object-level ownership check), JWT claim design (RS256), refresh token rotation with family-based theft detection, password reset lifecycle, file access via pre-signed URLs, and audit logging strategy.
```

---

**Phase 6 — Event-Driven Metering Designer**
```
Activate the PMS Event-Driven Metering Designer agent.

Using all previous agent outputs, design the complete event-driven subsystem. Cover: all domain events and integration events, event payloads (with concrete JSON examples), event flows for meter reading, meter replacement, tariff change, contract creation/termination, and profit recalculation. Include idempotency strategy, transactional outbox in monolith, and evolution to broker-based in microservices.
```

---

**Phase 7 — Financial Calculation Model**
```
Activate the PMS Financial Calculation Model agent.

Using all previous agent outputs, design the precise financial calculation model. Cover: consumption calculation with tariff splitting, meter replacement continuity logic (with numeric example), fixed cost pro-ration, contract income pro-ration, the complete profit formula, handling missing readings, handling corrected readings, historical recalculation triggers, and reporting consistency rules.
```

---

**Phase 8 — DevOps Automator**
```
Activate the PMS DevOps Automator agent.

Using all previous agent outputs, design the production-grade deployment approach. Cover: environment strategy (dev/staging/production), CI/CD pipeline stages, AWS infrastructure (ECS Fargate, RDS Multi-AZ, ElastiCache, S3), secret management (Secrets Manager), backup strategy with restore testing, database migration approach (Flyway), and observability setup checklist.
```

---

**Phase 9 — Site Reliability Engineer**
```
Activate the PMS Site Reliability Engineer agent.

Using all previous agent outputs, define the reliability and observability strategy. Cover: top reliability risks with severity, 5 concrete SLOs with SLI formulas (availability, latency, calculation freshness, reading durability, upload success), alerting thresholds, structured logging format, key metrics dashboard, distributed tracing setup, capacity planning for MVP vs 12-month growth, and incident response with severity levels and runbooks list.
```

---

**Phase 10 — Code Reviewer**
```
Activate the PMS Code Reviewer agent.

Critically review ALL previous agent outputs (Problem Analyst through SRE). Identify: strong points (specific, not generic), weak points, overengineering risks for MVP, underengineering risks, data consistency race conditions, security gaps, concrete simplifications for MVP, and concrete improvements needed before sprint 1 starts.
```

---

**Phase 11 — Architecture Consolidator (FINAL)**
```
Activate the PMS Architecture Consolidator agent.

Consolidate all previous agent outputs into the final architectural recommendation. Incorporate all Code Reviewer simplifications. Produce: final architecture decision, V1 module structure, future microservices extraction plan, complete API overview, database summary, security summary, event-driven summary, top 5 technical risks with mitigations, top 5 business risks, sprint-by-sprint MVP roadmap (12 sprints), and post-MVP roadmap.

Also produce ALL 7 Mermaid diagrams (syntax must be valid and renderable):
1. High-level architecture diagram
2. Modular monolith internal module diagram  
3. Target microservices diagram
4. Meter event flow diagram (sequenceDiagram)
5. JWT authentication flow diagram (sequenceDiagram)
6. Profitability calculation flow diagram (flowchart)
7. Complete ERD diagram (erDiagram)
```

---

## 🎯 Alternative: Run Everything in One Shot

If you want all phases in a single Claude Code session (not recommended — output will be very long):

```
Run all 11 PMS architecture agents in sequence, from Problem Analyst through Architecture Consolidator. 

The system to analyze is a Property Management System with these requirements:
[paste full business requirements here]

For each phase, explicitly state which agent is active, produce all deliverables for that phase, then proceed to the next. Do not skip any phase.
```

---

## 💡 Tips

- **Run one phase at a time** — gives Claude room to be thorough per agent
- **Save output between phases** — paste previous output as context for next agent
- **Challenge the Code Reviewer** — if you disagree with a simplification, push back and ask for the trade-off analysis
- **Business clarifications** — the Problem Analyst and Code Reviewer will surface ambiguities; answer them before proceeding to implementation

---

## 🔗 Based On

- [agency-agents](https://github.com/msitarzewski/agency-agents) — multi-agent framework for Claude Code
- Domain-Driven Design (Eric Evans)
- Building Microservices (Sam Newman)
- Designing Data-Intensive Applications (Martin Kleppmann)
