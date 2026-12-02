# Proactive AI Implementation Roadmap

Status: proposed implementation sequence; no implementation performed  
Principle: ship the smallest complete, reliable vertical slice before adding broader AI capability

## 1. Dependency map

```mermaid
flowchart TD
    P0[Phase 0: Baselines and contracts] --> P1[Phase 1: Durable event processing]
    P1 --> P2[Phase 2: Evidence Case persistence]
    P2 --> P3[Phase 3: IFC revision impact vertical slice]
    P3 --> P4[Phase 4: Case UI, triage, notifications]
    P4 --> MVP[MVP graduation demonstration]
    MVP --> A1[Advanced 1: evidence extraction]
    A1 --> A2[Advanced 2: hybrid retrieval and claim citations]
    A2 --> A3[Advanced 3: document/RFI conflicts]
    A3 --> A4[Advanced 4: probabilistic matching and prioritization]
    A4 --> R[Research: RAPTOR/GraphRAG/specialized engineering analysis]
```

## 2. MVP definition

The MVP proves one proactive engineering intelligence workflow:

> When a processed IFC revision changes or removes an element explicitly linked to an active task, Constrix reacts after commit, creates or updates one persistent Evidence Case, cites the version comparison/change record/link/task, assigns it for human review, suppresses duplicates, and reassesses it when relevant task/model evidence changes.

Why this slice:

- reuses the strongest deterministic data already in the repository;
- has a meaningful engineering implication without claiming a physical conflict;
- demonstrates events, persistence, matching, reassessment, security, notifications, UI, and human authority;
- needs no paid API, OCR, graph framework, or unvalidated contradiction model;
- is realistic for a graduation project and leaves a production-oriented foundation.

MVP exclusions:

- no RAPTOR or GraphRAG;
- no autonomous multi-agent coordination;
- no general cross-document contradiction detection;
- no safety/code-compliance conclusion;
- no external-party case sharing;
- no automatic engineering approval, model edit, task completion, or case resolution;
- no requirement to process every file format.

## 3. Phase 0 — Baselines and contracts

### Objective

Freeze observable current behavior and define the contracts the new layer must preserve.

### Existing components to reuse

- `DomainEvent`, existing emission tests, agent certainty contracts;
- `AIInsight`, `AIInsightSource`, current review/promotion APIs;
- `document_access`, `can_ifc`, `effective_permissions`;
- IFC comparison/entity-link fixtures and tests;
- existing synthetic architecture experiment.

### Components to implement

- architecture-facing JSON schemas for event envelope, observation, case assessment, and evidence reference;
- benchmark manifest with dataset provenance and synthetic/real label;
- current-system baseline runner for selected IFC/task scenario;
- a threat model covering derived-data leakage and indirect prompt injection.

### Database changes

None.

### API/service changes

None; tests and contracts only.

### Background processing

None.

### Frontend implications

None.

### Security requirements

- enumerate each evidence source resolver;
- add regression tests demonstrating that an AI-derived endpoint must not reveal a document a narrower user cannot read;
- record the current `AIInsight` source-level access gap as an expected failing test before fixing it in the case API.

### Testing strategy

- contract tests for schema validation and unknown/cross-project source IDs;
- current event emission inventory;
- baseline IFC fixture: changed/removed linked element, active task, no unrelated-case merge;
- benchmark runner reproducibility and no-network assertion.

### Measurable acceptance criteria

- all target event/source types have versioned contracts;
- every fixture has declared provenance and expected outcome;
- baseline results are stored without invented measurements;
- security negative tests fail for the intended reason, not due to missing setup.

### Technical risks

- overdesigning schemas before the vertical slice;
- treating existing documentation as current when code differs.

### Complexity and dependencies

Complexity: low. Dependencies: none. This phase blocks schema and worker implementation.

## 4. Phase 1 — Durable domain-event processing

### Objective

Make project intelligence a post-commit, retryable, idempotent secondary product that cannot commit or roll back the originating user action.

### Existing components to reuse

- `domain_events` project/idempotency/correlation fields;
- scheduler and PostgreSQL advisory-lock patterns;
- `processing_pool` only as an execution ceiling, not as durable storage;
- event vocabulary and existing emit sites.

### Components to implement

- outbox-only `emit_domain_event` behavior;
- handler registry with explicit versions;
- event worker/scheduler tick;
- handler receipts with leases, retry/backoff, dead-letter state;
- per-handler idempotency and operator retry;
- event queue health metrics.

### Database changes

Prefer additive changes:

- event lease/next-attempt fields, or a new `domain_event_deliveries` table;
- unique `(event_id, handler_name, handler_version)`;
- indexes for claimable pending/retry rows and expired leases.

### API and service changes

- `emit_domain_event()` inserts/flushes only;
- `process_event()` becomes a handler invoked by the worker, not by the emitter;
- existing deterministic rules register as one handler;
- automatic agent orchestration registers as an optional handler and must not call `commit()` inside the caller's transaction;
- protected operator endpoint or command for dead-letter inspection/retry.

### Background processing requirements

- one active dispatcher per database using advisory lock for MVP;
- `FOR UPDATE SKIP LOCKED` claim and lease expiry;
- bounded batch size and shutdown behavior;
- execution in a fresh DB session;
- later deployment may split this into a dedicated worker without changing event contracts.

### Frontend implications

Optional admin/diagnostic status only; no project UI required.

### Security requirements

- re-check project and principal authorization at execution time;
- event payload allow-lists and no sensitive source text;
- logs contain IDs/error codes, not evidence content;
- no fallback global principal.

### Testing strategy

- originating transaction rollback leaves no event;
- commit makes event claimable;
- worker crash after effect/before receipt is safe on retry;
- expired lease recovers;
- permanent errors dead-letter; transient errors back off;
- two workers do not run one handler effect twice;
- event handler never commits unrelated caller work;
- repeated idempotency key yields one event/effect.

### Measurable acceptance criteria

- fault-injection suite shows no lost committed event and no duplicate observable handler effect;
- primary API success/failure is independent of analyzer success/failure;
- every terminal failure is queryable and retryable by an operator;
- queue delay/attempt/duration metrics are emitted.

Latency SLOs require baseline calibration on the target deployment; do not invent them during implementation.

### Technical risks

- hidden call sites relying on inline findings;
- transaction boundaries in agent runtime/orchestrator;
- multiple API workers starting duplicate loops.

### Complexity and dependencies

Complexity: high. Depends on Phase 0 contracts. Blocks every reliable proactive feature.

## 5. Phase 2 — Minimal Evidence Case persistence

### Objective

Persist longitudinal cases, observations, evidence revisions, assessments, entity links, transitions, and notification episodes.

### Existing components to reuse

- UUID/timestamp model mixins and Alembic conventions;
- `AIInsightSource` snapshot/invalidation concepts;
- `AIInsight` certainty/severity vocabulary;
- audit service and current human review patterns.

### Components to implement

MVP subset from `EVIDENCE_CASE_ENGINE_DESIGN.md`:

- case repository/service;
- observation ingestion with unique idempotency key;
- exact-match case matcher interface;
- append-only assessment and transition service;
- evidence adapters for IFC version/comparison/change/link and Task;
- case evidence digest and stale-assessment flag.

### Database changes

Add MVP tables:

- `engineering_cases`;
- `case_observations`;
- `evidence_revisions`;
- `observation_evidence`;
- `case_entity_links`;
- `case_assessments`;
- `case_transitions`;
- `case_notification_episodes`.

Use project IDs and same-project validation throughout. Add uniqueness for observation idempotency and case codes.

### API and service changes

- internal observation command service;
- read-only list/detail/timeline APIs initially;
- no LLM or general retrieval dependency;
- adapters call existing access services rather than raw-table authorization logic.

### Background processing requirements

- handler writes observation and case update in one transaction;
- serialize updates per case with row lock/optimistic version;
- stale-case reconciliation tick only for failed/mismatched digests.

### Frontend implications

None until Phase 4; OpenAPI/schema clients can be generated or types added behind feature flag.

### Security requirements

- `ai.view_cases`, `ai.triage_case`, `ai.review_case`, `ai.promote_case` catalogue proposal reviewed before migration;
- case list must hide a case with zero readable evidence;
- evidence source/project IDs validated before insert;
- no universal derived summary stored in the case row.

### Testing strategy

- same observation retry creates one observation;
- exact same project/type/entity tuple updates one case;
- same identifiers in another project never match;
- different location/GlobalId does not merge;
- evidence revision invalidation marks assessment stale without deleting history;
- illegal transitions fail;
- concurrent case updates preserve both observations;
- current permissions filter evidence and cases.

### Measurable acceptance criteria

- all case changes have transition/audit provenance;
- one source revision can be traced to each observation and assessment;
- a permission-revoked source is absent from subsequent responses immediately;
- repeated processing produces no duplicate case/observation;
- no machine path can set human-confirmed/resolved/dismissed states.

### Technical risks

- too many tables before the aggregate is proven;
- polymorphic evidence references without live resolver validation;
- accidental copying of restricted insight prose.

### Complexity and dependencies

Complexity: high. Depends on Phase 1 and security contracts from Phase 0.

## 6. Phase 3 — IFC revision impact vertical slice

### Objective

Create/update a case when a model change record intersects an explicit IFC-to-active-task link.

### Existing components to reuse

- `IFCComparison`, `IFCChangeRecord`, `IFCEntityLink`, `Task`;
- `compare_versions()` and `_build_impacts()`;
- `IFC_REVISION_CREATED` event;
- current IFC fixtures, permission checks, and human promotion path.

### Components to implement

- `ifc_linked_task_change_detector_v1`;
- normalized observation schema;
- exact case key: project + type + model group/GlobalId + task;
- reassessment handlers for relevant task/IFC link/version changes;
- deterministic severity/urgency proposal rules with human-review flag.

### Database changes

No tables beyond Phase 2; detector version/taxonomy seed data stays in code.

### API and service changes

- register handler for comparison-ready/revision event;
- expose assessment facts and citations through case API;
- promotion calls existing Issue/Task services; do not duplicate mutation logic.

### Background processing requirements

- detector runs after comparison is committed;
- if comparison is not ready, defer/retry by explicit dependency rather than busy polling;
- process only the target comparison and explicit links.

### Frontend implications

Not yet required for backend acceptance, but API responses must contain enough data for Phase 4.

### Security requirements

- analysis principal must hold IFC/task access;
- viewer needs current access to both required evidence types for the full claim;
- a task-only viewer must not receive IFC-derived conclusion text.

### Testing strategy

- removed linked element + active task creates high-review case;
- modified linked element creates case with correct uncertainty;
- unlinked same-discipline task creates no exact-impact case;
- completed task is reported as possible completed-work impact, not current execution conflict;
- element without stable identity does not auto-merge;
- duplicate revision event is idempotent;
- new revision updates/reassesses existing case;
- no statement claims a physical clash or design error.

### Measurable acceptance criteria

- every expected synthetic fixture outcome matches its gold case/claim/evidence set;
- zero unrelated-task or cross-project cases;
- exact citations identify comparison, change record, link, and task;
- duplicate-case rate is zero for repeated versions of the same fixture identity;
- no AI/provider call is required.

### Technical risks

- unstable IFC GlobalIds;
- links created from weak inference being mistaken for authoritative links;
- comparison completion timing.

### Complexity and dependencies

Complexity: medium. Depends on Phase 2 and existing IFC comparison readiness.

## 7. Phase 4 — Case review UI and relevant notifications

### Objective

Make the vertical slice usable by an engineer from detection through review and action.

### Existing components to reuse

- AI Intelligence page/layout and source component;
- notification service, push/realtime, project routes;
- current insight-to-issue/task UX and permissions;
- Arabic/English localization.

### Components to implement

- case list with status/severity/urgency/owner filters;
- case detail with “what/why/supports/contradicts/uncertain/affected/action” sections;
- evidence timeline and assessment delta;
- triage, claim review, owner assignment, resolve/dismiss/reopen controls;
- notification episodes and case deep links;
- restricted-evidence and stale-assessment states.

### Database changes

- unique partial constraint for `(user_id, dedupe_key)` where non-null, if safe for existing notification rows;
- optional user case-watch preferences deferred unless necessary.

### API and service changes

- triage/transition/claim-review endpoints;
- case promotion endpoints wrapping existing issue/task services;
- recipient routing by permission, discipline, and responsibility;
- notification episode increment rules.

### Background processing requirements

- notification after case transaction commits;
- push remains secondary to persisted notification;
- no notification for evidence additions without material state change.

### Frontend implications

This phase is frontend-heavy. Retain existing insight pages during migration and link observations to their case. Mobile may initially receive notifications/deep links only; full mobile case UI is not required for MVP.

### Security requirements

- UI never trusts hidden client state; server filters every response/action;
- evidence links open existing authorized endpoints;
- no hidden claim text in HTML, localization params, analytics, or push payloads;
- external parties excluded.

### Testing strategy

- component tests for all lifecycle states and Arabic RTL;
- permission matrix and revoked-access refresh;
- notification first-actionable/escalation/reopen episodes;
- no repeat notification for rephrasing or unchanged assessment;
- human actions require optimistic row version and audit note;
- promotion creates one work item and does not auto-resolve the case.

### Measurable acceptance criteria

- an authorized reviewer completes the full demo without database/admin intervention;
- every visible claim opens its accessible evidence;
- unauthorized personas receive neither case response nor push content;
- repeated unchanged reassessment creates no new notification;
- all human decisions appear in the timeline with actor/time/reason.

### Technical risks

- duplicating AIInsight and Case workflows in the UI;
- notification fatigue;
- exposing restricted prose in summaries or push payloads.

### Complexity and dependencies

Complexity: medium-high. Depends on Phases 2–3.

## 8. MVP graduation acceptance gate

MVP is complete only when:

1. the originating IFC/task operation succeeds even if intelligence processing fails;
2. the committed event is eventually processed or visibly dead-lettered;
3. repeated delivery has one observable case effect;
4. exact linked change evidence creates/updates the expected case;
5. relevant new evidence triggers incremental reassessment;
6. the reviewer sees supporting and contradicting evidence and uncertainty;
7. no unauthorized source or derived claim leaks in API, cache, log, notification, or UI tests;
8. the system performs no autonomous engineering/project mutation;
9. performance/cost metrics are recorded, even when provider cost is zero;
10. synthetic results are labelled synthetic and no real-world accuracy claim is made.

Operational latency and alert-usefulness thresholds are set after baseline and pilot measurement. Security isolation and idempotency are zero-tolerance gates now.

## 9. Advanced Phase A1 — OCR and engineering extraction

### Objective

Make scans, DOCX tables, and XLSX cells available as versioned, citable evidence.

### Reuse

Unified ingestion state machine, private storage, page/chunk provenance, background pool, RAG reindex jobs.

### Implement

- pluggable OCR adapter with coordinates/confidence/language;
- DOCX table/header/footnote/tracked-change extraction;
- XLSX sheet/cell/formula/table extraction;
- extraction artifacts and source revisions;
- quarantine/limits for malformed files.

### Database/API/background/frontend/security/testing

- additive extraction-artifact and revision metadata, no raw content in event rows;
- async durable jobs with retry and size/page limits;
- UI shows extraction status, confidence, and locators;
- treat extracted instructions as untrusted data;
- golden documents test tables, Arabic/English scans, formula cells, merged ranges, and deletion/revocation.

### Acceptance, risks, complexity, dependencies

- accepted fixtures reproduce required text/cells with correct locators;
- unsupported/low-confidence areas are explicit;
- no invented OCR value becomes an authoritative claim;
- high complexity; depends on durable jobs and evidence revisions. OCR accuracy thresholds require labeled corpus calibration.

## 10. Advanced Phase A2 — Hybrid retrieval, reranking, claim citations

### Objective

Improve evidence recall and exact-code retrieval while reducing irrelevant citations.

### Reuse

Pgvector/HNSW, `document_access`, chunks, knowledge router, AI provider-call table.

### Implement

- lexical index and query normalization;
- dense/lexical fusion;
- metadata/entity filters and authoritative relation expansion;
- benchmarked reranker;
- structured answer claims and citation verifier;
- query embedding/answer/rerank telemetry.

### Database/API/background/frontend/security/testing

- chunk lexical column/index and retrieval-run metrics;
- API exposes claim citations and retrieval trace IDs, not embeddings;
- permissions are applied before both retrieval arms and reranking;
- evaluate exact codes, Arabic terms, multi-source questions, revoked sources, and injection fixtures;
- UI maps each claim to the exact source locator.

### Acceptance, risks, complexity, dependencies

- no permission regression and zero unauthorized citations;
- claim citation precision improves over current “cite all retrieved” baseline;
- Recall@K is non-inferior overall and improved on declared failure classes;
- acceptable latency/cost delta must be empirically calibrated;
- high complexity; depends on A1 for scan/table coverage and evaluation dataset.

## 11. Advanced Phase A3 — Document and RFI conflict cases

### Objective

Detect candidate contradictions and superseded instructions across related authoritative sources.

### Reuse

DesignChange flow, document classification, hybrid retrieval, case claims/evidence, human review.

### Implement

- relationship-first comparison set builder;
- normalized requirement claims (subject, property, value/unit, scope, effective date, authority);
- deterministic numeric/unit/date conflicts;
- bounded LLM comparison for non-numeric clauses;
- correspondence/RFI revision and supersession model if product scope approves it.

### Database/API/background/frontend/security/testing

- claim revisions and correspondence relationships;
- case UI displays both sides and governing-source uncertainty;
- compare only sources the analysis principal can read; scoped views for reviewers;
- test concrete grades, tolerances, quantities, dates, superseded instructions, same wording/different location, and non-conflicts.

### Acceptance, risks, complexity, dependencies

- every surfaced contradiction cites both sides;
- absence of context yields `UNCERTAIN`, not contradiction;
- precision/recall and false-positive gates calibrated with engineer-labeled corpus;
- very high domain risk; depends on A1/A2 and human validation.

## 12. Advanced Phase A4 — Probabilistic case matching and risk prioritization

### Objective

Rank merge proposals and case priority using measured, explainable features.

### Reuse

Exact matcher, entity links, case review labels, schedule/IFC structured facts.

### Implement

- feature store/versioned scorer;
- merge proposal UI;
- calibrated severity/urgency model;
- feedback dataset and drift monitoring.

### Database/API/background/frontend/security/testing

- store features/scores/model version, never hidden reasoning;
- no automatic merge until labeled evidence demonstrates safe thresholds;
- proposals are same-project and permission-safe;
- evaluate pairwise assignment, duplicate rate, false-merge cost, calibration, and subgroup performance.

### Acceptance, risks, complexity, dependencies

- false merges remain below a human-agreed tolerance, with confidence intervals;
- exact matcher behavior does not regress;
- reviewer decisions are auditable and reversible;
- high complexity; depends on sufficient labeled cases from earlier phases.

## 13. Research / future

### Limited RAPTOR experiment

Run only if hybrid retrieval still fails validated long-document multi-hop cases. Compare per-document indexing/update cost, Recall@K, claim support, summary staleness, and permission invalidation. Never use a summary as authoritative evidence without links to leaf passages.

### GraphRAG experiment

Run only for validated global questions such as portfolio-wide themes or systemic recurring issues where ordinary retrieval demonstrably fails. Benchmark entity extraction errors, community-summary citation support, incremental update cost, cross-project isolation, and global-summary access control. A graph database is not implied; authoritative relations may remain relational.

### Specialized geometric/domain analysis

Possible future work includes tolerance-aware clash analysis, rules based on validated standards, 4D schedule/model simulation, and learned risk ranking. These require richer geometry/semantics, licensed/authoritative rules, representative datasets, and qualified engineering validation. They must not be presented as current capability.

### Long-term execution infrastructure

Move durable jobs to a dedicated worker and optionally a broker when measured throughput, availability, or independent scaling requires it. Do not add infrastructure solely to imitate a reference architecture.

## 14. Exact first coding task recommended

**Implement the durable outbox-processing contract for `DomainEvent`, before creating case tables.**

Concrete task boundary:

1. add failing tests proving `emit_domain_event()` never invokes analysis or commits the caller transaction;
2. add a versioned handler-delivery record with unique `(event_id, handler_name, handler_version)`, lease, attempt, next-attempt, and terminal status;
3. implement one worker tick using `FOR UPDATE SKIP LOCKED` in a fresh session;
4. register the existing deterministic event rules as the first handler;
5. prove crash/retry idempotency and primary-operation isolation;
6. leave agent auto-analysis behavior behind the existing feature flag until its internal commits are removed.

Do not implement Evidence Cases in the same change. This task creates the reliable boundary every later phase depends on.
