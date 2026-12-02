# Constrix Proactive Engineering Intelligence Architecture

Status: proposed architecture, not implemented  
Scope: repository state inspected on 2026-10-30  
Audience: backend, AI, BIM, security, product, and research reviewers

## 1. Decision in one page

Constrix should evolve through a **modular event-driven hybrid intelligence pipeline**:

1. deterministic project and IFC checks establish facts and candidates;
2. permission-aware retrieval gathers only relevant, readable evidence;
3. selective LLM calls extract or compare bounded claims when deterministic logic cannot;
4. a persistent Evidence Case Engine correlates observations over time;
5. humans review, confirm, dismiss, assign, and act.

This is not a new chatbot and not a network of autonomous agents. The five existing agents remain useful bounded analyzers, but they become optional producers of observations rather than the architecture's control plane. PostgreSQL remains the primary coordination substrate for the MVP. The existing `domain_events` table should become a durable transactional outbox processed after the originating transaction commits.

The first demonstrable vertical slice should be narrow: **an IFC revision changes or removes an element explicitly linked to an active task; Constrix creates or updates one persistent engineering case, explains the evidence, and asks a person to review it.** It requires no new LLM capability and proves event handling, correlation, reassessment, permissions, auditability, and human authority end to end.

## 2. Method and evidence quality

The assessment is code-first. The requested prior report, `docs/AI_ARCHITECTURE_DEEP_STUDY_AR.md`, was not present in the working tree on 2026-10-30, so none of its conclusions were assumed. The following experiment artifacts were inspected and the benchmark was rerun without network access:

- `research/ai_architecture_study/README.md`
- `research/ai_architecture_study/benchmark.py`
- `research/ai_architecture_study/synthetic_cases.json`
- `research/ai_architecture_study/results.json`

The rerun reproduced the qualitative result: for two authored synthetic cases, flat retrieval and explicit-relation expansion both returned all four expected sources with no declared access leaks. This does **not** validate production embeddings, answer quality, relation extraction, RAPTOR, GraphRAG, or external validity. It only supports a conservative decision: reuse authoritative relations before adding a graph framework.

Repository findings below use four labels:

- **Existing / functional**: implemented and covered by relevant tests.
- **Existing / incomplete**: useful implementation exists, but is not sufficient for proactive case intelligence.
- **Missing**: no repository capability was found.
- **Requires validation**: code exists, but deployment state, production behavior, or engineering validity cannot be established from the repository alone.

## 3. Current architecture verdict

### 3.1 Existing and functional

| Capability                                       | Repository evidence                                                                                                                                                                                                                  | Architectural value                                                                                                                                        |
| ------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Project-scoped domain-event persistence          | `app/models/ai_governance.py:55-77`; `app/services/domain_event_dispatcher.py:18-62`                                                                                                                                                 | Events carry project, entity, actor, correlation, idempotency, attempts, and status. `(project_id, idempotency_key)` is unique.                            |
| Real event emissions                             | Documents `app/api/documents.py:241-253`; design changes `app/api/design_changes.py:206-218`; tasks `app/api/tasks.py`; progress `app/services/task_progress_service.py:63-77`; IFC `app/services/ifc_processing_service.py:287-301` | The proactive layer has real triggers, not only declared subscriptions. `test_domain_event_emission.py` statically and behaviorally checks the vocabulary. |
| Deterministic event checks                       | `app/services/domain_event_dispatcher.py:92-161`                                                                                                                                                                                     | Task progress/status/date rules and limited task-to-IFC class checks already produce reviewable findings.                                                  |
| Bounded analyzer contracts                       | `app/services/agents/contracts.py:25-141`; registry at `app/services/agents/registry.py:18-100`                                                                                                                                      | Certainty ceilings and evidence requirements are enforced in code. Agents have explicit tool grants and no write tools.                                    |
| Event-triggered analysis, gated off by default   | `app/services/agents/event_subscriber.py:83-118`; `app/core/config.py:67`                                                                                                                                                            | Automatic analysis exists and uses an active assigned project manager's authority. No manager means skip; no system-superuser fallback.                    |
| Agent run audit records                          | `app/models/agent_run.py`; `app/services/agents/orchestrator.py:140-167`                                                                                                                                                             | Trigger, principal, tool calls, output, status, and duration are recorded.                                                                                 |
| Notification relevance controls                  | `app/services/agents/notification_policy.py`; dedupe in `event_subscriber.py:121-180`                                                                                                                                                | Low-confidence and uncertain findings can remain in the queue without push; one notification per current finding is supported.                             |
| Permission-aware RAG                             | `app/services/document_access.py`; `app/services/rag/store.py:273-384`                                                                                                                                                               | Retrieval requires project scope and explicit readable IDs for both source types; empty means none.                                                        |
| pgvector/HNSW retrieval                          | `app/models/document_chunk.py:73-152`; migration `c63fa2b5e819_pgvector_embeddings.py`; `app/services/rag/store.py:220-398`                                                                                                          | Native `vector(N)`, cosine ordering in PostgreSQL, HNSW, dimension checks, and filtered iterative scans are implemented.                                   |
| Grounded answer refusal                          | `app/services/rag/answering.py:171-230`                                                                                                                                                                                              | No context means no LLM call; an explicit insufficient-context sentinel exists.                                                                            |
| Unified text indexing for PDF, DOCX, and text    | `app/services/rag/text_source.py:49-176`                                                                                                                                                                                             | Library documents and ingested files share chunks and retrieval.                                                                                           |
| Deterministic knowledge routing                  | `app/services/knowledge_router.py`; `app/api/knowledge.py`                                                                                                                                                                           | Structured project data, site reports, IFC, and documents are routed separately instead of forcing all questions through vector search.                    |
| IFC version and change intelligence              | `app/models/ifc.py`; `app/services/ifc_processing_service.py:392-453`                                                                                                                                                                | Immutable versions, element facts, comparisons, change records, explicit entity links, and impact suggestions exist.                                       |
| Bounded geometric candidate detection            | `app/services/ifc_interference.py`                                                                                                                                                                                                   | Real tessellated AABBs, unit checks, spatial bucketing, capped confidence, and “potential interference” language avoid claiming a verified clash.          |
| Source traceability and invalidation primitive   | `app/models/collaboration.py:133-151`; `app/services/ai_traceability_service.py`                                                                                                                                                     | Normalized sources have snapshot hashes and validity state; some source changes can mark insights outdated.                                                |
| Human promotion path                             | `app/api/ai_intelligence.py:164-213`                                                                                                                                                                                                 | Insights are reviewed and only a permitted person promotes one to an issue or task.                                                                        |
| Configurable project RBAC and document isolation | `app/services/authorization.py`; `app/services/document_access.py`; `docs/RBAC.md`                                                                                                                                                   | External parties are deny-by-default for documents; effective permissions are resolved server-side.                                                        |
| Existing review UI                               | `frontend/src/features/ai-intelligence/`; `frontend/src/features/agents/`                                                                                                                                                            | The platform already has a queue, sources view, agent runs, and human review actions.                                                                      |

### 3.2 Existing but incomplete

| Capability              | Verified limitation                                                                                                                                                                                                                  | Consequence                                                                                                                                             |
| ----------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Domain-event processing | Phase 0/1 now makes `emit_domain_event()` a flush-only transactional outbox write. A PostgreSQL-backed worker claims committed deliveries and the agent runtime/orchestrator no longer commit the caller transaction.                | Request transactions no longer contain event-handler or automatic-agent latency. The MVP worker is still hosted by the application scheduler.           |
| Retry semantics         | Versioned per-handler receipts now carry leases, bounded attempts, deterministic backoff/jitter, lease recovery and dead-letter state.                                                                                               | At-least-once processing is durable, but long handlers still need a future lease heartbeat and every handler effect must remain idempotent.             |
| Cooldown/deduplication  | Ten-minute cooldown is per agent and project (`agents/subscriptions.py:33-39, 108-135`).                                                                                                                                             | A second materially different event can be suppressed merely because the same agent ran recently.                                                       |
| Event coverage          | `PROJECT_STRUCTURE_CHANGED` is intentionally unemitted (`tests/test_domain_event_emission.py:64-66`). Unified ingestion upload/process completion does not emit the proactive `DOCUMENT_UPLOADED` event.                             | Some meaningful changes never trigger analysis. A document event can also precede indexing readiness.                                                   |
| Source invalidation     | Direct invalidation calls were found for task and field-submission changes, not comprehensively for documents, IFC revisions, design changes, issues, correspondence, or permission changes.                                         | Findings can remain “current” after relevant evidence changed or access was revoked.                                                                    |
| Insight identity        | Agent fingerprint is `(agent, project, code, affected)` (`agents/runtime.py:94-105`).                                                                                                                                                | It deduplicates one analyzer output but cannot represent a multi-observation case, split/merge, evolving claims, or several episodes of the same issue. |
| Insight evidence        | `AIInsight` stores one mutable JSON payload; `AIInsightSource` defaults to `RAW` with no real source version when agents register it (`agents/runtime.py:198-203`).                                                                  | There is no append-only evidence revision history or reliable claim-to-source mapping.                                                                  |
| Document consistency    | `document_consistency_agent()` explicitly retrieves requirements and says contradiction detection is not implemented (`agents/analyzers.py:273-300`).                                                                                | Cross-document conflicts remain a manual conclusion.                                                                                                    |
| PDF extraction          | Scans produce `NO_TEXT_LAYER`; OCR is explicitly unsupported (`rag/pdf_text.py:142-149`, `ingestion/processors/pdf.py:80-90`).                                                                                                       | Common construction scans are invisible to retrieval.                                                                                                   |
| DOCX extraction         | Body XML only; tables, headers, footnotes, tracked changes, and layout are omitted (`ingestion/processors/office.py:1-19`).                                                                                                          | Requirements in tables or revision markup may be lost.                                                                                                  |
| XLSX extraction         | Sheet names only; no cell values (`ingestion/processors/office.py:126-175`).                                                                                                                                                         | BOQ, schedule, and material data in spreadsheets cannot become evidence.                                                                                |
| Retrieval quality       | `retrieve()` embeds the query and executes one dense top-k search (`rag/retrieval.py:94-153`). No lexical retrieval, fusion, metadata-aware retrieval, or reranker was found.                                                        | Exact codes, clause numbers, element tags, and multilingual terms may be missed.                                                                        |
| Citation precision      | `AnswerService` returns a citation for every retrieved chunk, not the passages actually used (`rag/answering.py:127-144, 225-229`).                                                                                                  | A citation proves retrieval, not claim-level support.                                                                                                   |
| Cost telemetry          | Index embeddings are logged in `AIProviderCall` (`rag/ingestion.py:218-249, 416-422`). Query embeddings and RAG answer calls are not. Voice calls record latency but not token usage in the inspected path (`api/voice.py:228-294`). | Per-event, per-case, and end-to-end AI cost cannot be measured.                                                                                         |
| Notification dedupe     | Application-level lookup and non-unique index (`notification.py:18-27`; `notification_service.py:102-135`). Agent key is permanent per insight.                                                                                      | Concurrent duplicate creation is possible, and a materially worsened/reopened case may never notify again.                                              |
| Background execution    | In-process `ThreadPoolExecutor` (`processing_pool.py`) and asyncio scheduler with PG advisory locks (`scheduler.py`).                                                                                                                | Bounded, useful for the MVP, but queued jobs are not durable across process termination.                                                                |
| RFI representation      | The platform deliberately uses `DesignChange` as its RFI flow (`docs/AGENTS.md`; `models/design_change.py`).                                                                                                                         | Formal correspondence threads, question/answer revisions, due dates, and instruction supersession are not represented as first-class evidence.          |

### 3.3 Missing

- A persistent engineering case aggregate with ownership, lifecycle, claims, evidence roles, revisions, and reassessment.
- Observation-to-case matching, cautious merge/split workflow, and duplicate-case measurement.
- Claim-level evidence support/contradiction verification.
- OCR, spreadsheet cell/table extraction, and robust engineering table extraction.
- Hybrid lexical+dense retrieval and reranking.
- Security labels/access fingerprints for derived summaries and caches.
- Per-event and per-case cost/latency accounting.
- An engineering-labeled evaluation corpus and real-world pilot validation.

### 3.4 Requires further validation

- Whether RAG and automatic agents are enabled in any deployment; both default off where cost or notifications are involved.
- Production corpus size, language mix, scan rate, document types, IFC quality, stable GlobalId prevalence, and percentage of IFC elements explicitly linked to tasks/issues.
- Real retrieval recall and citation support; no production benchmark was found.
- Whether AABB candidate interference is useful enough for field teams; it is intentionally not proof of a physical clash.
- Whether the configured project manager can read all evidence needed by automatic analysis on every project.
- Operational behavior of in-process pools under multi-worker restarts and long IFC/indexing jobs.

## 4. Target architecture

```mermaid
flowchart LR
    U[Project mutation] --> TX[(Business transaction)]
    TX --> E[(domain_events outbox)]
    E --> W[Durable event worker]
    W --> R[Event router and debounce]
    R --> A[Evidence acquisition]
    R --> D[Deterministic detectors]
    A --> X[Permission-aware retrieval]
    D --> O[Observations]
    X --> L[Selective bounded LLM analysis]
    L --> O
    O --> M[Case matcher]
    M --> C[(Living Evidence Cases)]
    C --> Q[Reassessment engine]
    Q --> P[Priority and notification policy]
    P --> H[Human review and action]
    H --> C
    C --> API[Case API and safe summary views]
```

### 4.1 Control-plane principles

1. **Events wake modules; they do not carry conclusions.** Event payloads contain identifiers, versions, and changed fields, not copied document text.
2. **Read current authoritative state.** An analyzer treats an event as a hint and resolves the current source revision through existing services.
3. **Deterministic before probabilistic.** Dates, statuses, explicit links, IFC changes, dependencies, and permissions are evaluated without an LLM.
4. **LLM calls are bounded transformations.** They may extract candidate claims, compare supplied claims, or phrase a summary; they do not choose tools, authorize reads, or mutate project data.
5. **Observations are not cases.** Many observations can update one case; one uncertain observation can remain unmatched.
6. **Claims are not facts by default.** Claim type, origin, support state, uncertainty, and human verification are stored separately.
7. **Derived data never widens access.** Every response and cache is computed against the caller's current readable evidence set.
8. **No autonomous engineering approval.** The system may recommend; only authorized humans approve designs, close safety-critical issues, or change authoritative project state.

## 5. Project Event Intelligence

### 5.1 Reuse and required changes

Keep `DomainEvent`, its project scope, correlation, idempotency, and current emit sites. Change its execution model:

- `emit_domain_event()` inserts the event in the same transaction as the business change and does not call analyzers or commit.
- A worker claims committed rows using `SELECT ... FOR UPDATE SKIP LOCKED` and a lease.
- Processing is at-least-once; every handler effect is idempotent.
- The existing scheduler/advisory-lock approach is acceptable for one MVP worker. A dedicated worker process is the production direction; a message broker is not required yet.

### 5.2 Event envelope

```json
{
  "eventId": "uuid",
  "schemaVersion": 1,
  "eventType": "IFC_REVISION_CREATED",
  "projectId": "uuid",
  "entity": {
    "type": "IFC_MODEL_VERSION",
    "id": "uuid",
    "version": "row-version-or-revision"
  },
  "occurredAt": "timestamp",
  "recordedAt": "timestamp",
  "actorUserId": "uuid-or-null",
  "correlationId": "business-operation-id",
  "causationId": "parent-event-id-or-null",
  "idempotencyKey": "stable-operation-key",
  "changedFields": ["processingStatus", "activeVersionId"],
  "payload": { "baseVersionId": "uuid", "targetVersionId": "uuid" },
  "sensitivity": "PROJECT_INTERNAL"
}
```

Do not put document contents, commercial values, or prompts in the envelope. Payload fields are allow-listed per event schema.

### 5.3 Routing and processing records

Use a static handler registry, not dynamic agent discovery:

```text
IFC_REVISION_CREATED -> ifc_change_observer, task_impact_observer
DOCUMENT_INDEXED     -> document_requirement_observer
DESIGN_CHANGE_CREATED/UPDATED -> design_change_observer
TASK_UPDATED/PROGRESS_CHANGED -> schedule_observer, case_reassessment
FIELD_SUBMISSION_VERIFIED -> field_evidence_observer, case_reassessment
CASE_EVIDENCE_CHANGED -> case_reassessment
PERMISSION_SCOPE_CHANGED -> summary_cache_invalidator
```

Each `(event_id, handler_name, handler_version)` has one processing receipt. A handler can be retried safely and upgrades can intentionally reprocess with a new version.

Recommended processing metadata:

- `status`: pending, leased, succeeded, retry, dead_letter;
- `lease_owner`, `lease_expires_at`;
- `attempt_count`, `next_attempt_at`;
- `error_class`, redacted `error_code`, operator-only detail;
- `started_at`, `completed_at`, `duration_ms`;
- counts of observations/cases changed and provider calls.

Retry transient database/provider/timeouts with exponential backoff and jitter. Validation and unsupported-format errors are terminal. After a configured maximum, dead-letter the handler receipt, preserve the event, expose an operator retry, and do not roll back the user's original action.

### 5.4 Ordering, bursts, and recovery

- Do not require global event ordering. Use entity revision/row version and read current state.
- Coalesce bursts by `(project, handler, affected-scope)` after commit, not by agent+project alone.
- Never discard a distinct entity change because another event happened in the last ten minutes.
- If multiple events update the same case, serialize reassessment per case with a database advisory lock or row lock.
- A scheduled reconciliation scans only stale/failed receipts and cases whose evidence digest is out of date. It does not reanalyze the whole project.

## 6. Evidence acquisition and retrieval

### 6.1 Source pipeline

```mermaid
flowchart TD
    S[Source revision] --> V[Validate type, size, malware policy]
    V --> E{Extractor}
    E -->|PDF text| P[Page text]
    E -->|Scanned PDF/image| O[OCR with page coordinates]
    E -->|DOCX| D[Paragraphs, tables, headers, tracked revision metadata]
    E -->|XLSX| X[Sheets, cells, formulas, merged ranges, tables]
    E -->|IFC| I[Existing deterministic IFC facts]
    P --> N[Normalize and provenance-tag]
    O --> N
    D --> N
    X --> N
    I --> N
    N --> C[Metadata-aware chunks and structured facts]
    C --> B[Dense index]
    C --> K[Lexical index]
    C --> G[Authoritative entity links]
```

Add formats incrementally:

1. OCR for scanned PDFs/images, retaining page, block coordinates, language, OCR confidence, and original image hash.
2. XLSX cell/table extraction with sheet and range citations. Formula values and formulas must be distinguishable.
3. DOCX tables, headers/footers, tracked changes, and paragraph identifiers. “Page 1” is not adequate for a long unrendered DOCX; cite paragraph/table identifiers or a rendered page artifact.
4. Engineering correspondence as immutable message revisions with sender, recipients, thread, timestamp, attachments, and supersession links.

### 6.2 Metadata-aware chunking

Keep current token limits as configurable inputs, but chunk on engineering boundaries before token windows:

- document/revision/title;
- section, clause, table, sheet/range;
- discipline, package, location/storey/space;
- document status and approval state;
- issue date/effective date;
- entity identifiers such as task code, RFI/design-change code, material code, IFC GlobalId.

Every chunk must carry source revision and extraction version. A corrected file creates a new evidence revision; it does not silently rewrite historical evidence used by an earlier assessment.

### 6.3 Hybrid retrieval and reranking

Retain pgvector/HNSW. Add PostgreSQL full-text or trigram lexical retrieval over the same permission-filtered candidate set. Retrieval flow:

1. resolve readable source revisions for the current principal;
2. deterministic filters for project, status, date, discipline, and named entities;
3. dense top-N and lexical top-N independently;
4. reciprocal-rank fusion or another deterministic fusion;
5. relation expansion only over authoritative existing links (`IFCEntityLink`, task dependencies, document-task relationships, design-change disciplines, confirmed case links);
6. rerank a small candidate set;
7. enforce a context and cost budget;
8. return passage IDs and scores for evaluation.

The reranker may be a local cross-encoder or an LLM only after benchmark comparison. Exact codes and clause numbers should receive lexical boosts. Arabic normalization must be measured, not assumed.

### 6.4 Claim-level citation verification

The answer generator returns structured claims:

```json
{
  "claims": [
    {
      "text": "The approved specification requires C35/45.",
      "citationChunkIds": ["uuid"],
      "support": "SUPPORTED",
      "uncertainty": null
    }
  ],
  "answerStatus": "SUPPORTED|PARTIAL|INSUFFICIENT_CONTEXT"
}
```

A verifier checks that every factual claim references at least one supplied chunk and that the cited span contains the material assertion. Unsupported claims are removed or labelled unresolved. API citations are built only from cited chunk IDs, not every retrieved passage. Numerical values, dates, material grades, and clause identifiers receive stricter exact-match checks before an LLM entailment check.

### 6.5 RAPTOR and GraphRAG decision

- RAPTOR recursively clusters and summarizes chunks to retrieve at multiple abstraction levels. It addresses long-document and multi-hop context, but adds summary generation, invalidation, and permission complexity. Original paper: <https://arxiv.org/abs/2401.18059>.
- GraphRAG builds an LLM-extracted entity graph and community summaries, primarily demonstrating value for global sensemaking questions over large corpora. Original paper: <https://arxiv.org/abs/2404.16130>; implementation overview: <https://microsoft.github.io/graphrag/index/overview/>.

Neither is justified for the MVP. The current synthetic probe does not test them and shows no deficit that explicit authoritative relations solve better than flat retrieval on its two cases. Adoption gate:

1. build a representative Constrix benchmark;
2. compare current dense, hybrid+rerank, authoritative-relation expansion, limited RAPTOR, and GraphRAG;
3. require a meaningful quality gain at acceptable indexing/update cost and no permission regression;
4. prefer limited per-document RAPTOR only for verified long-document multi-hop failures;
5. consider GraphRAG only for validated global portfolio/corpus sensemaking, not ordinary case detection.

## 7. Engineering conflict and impact analysis

### 7.1 Capability boundaries

| Conflict class                                    | Realistically achievable with current data           | Additional requirements                                                                                             |
| ------------------------------------------------- | ---------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------- |
| Task status/progress/date inconsistency           | Yes, deterministic                                   | Better event reliability and case persistence                                                                       |
| Task dependency/schedule risk                     | Yes, from `TaskDependency` and existing CPM          | Valid, maintained dependencies and calibrated rules                                                                 |
| IFC revision impacts explicitly linked task/issue | Yes, high confidence about the link and change       | Human judgment about engineering consequence                                                                        |
| Discipline-only IFC impact                        | Candidate only (`ifc_processing_service.py:662-670`) | Better explicit scope links or reviewed mappings                                                                    |
| Potential structural/service interference         | Candidate only from AABB overlap                     | More precise geometry, tolerances/clearances, discipline rules, model alignment, engineer review                    |
| Document requirement contradiction                | Partially: retrieval exists; contradiction does not  | Reliable extraction, claim normalization, authoritative-document precedence, evaluation                             |
| RFI/design-change contradiction or supersession   | Partially, using `DesignChange`                      | First-class correspondence/revision links and response state                                                        |
| Design change affecting active tasks              | Partially from discipline and explicit IFC links     | Task scope links, location/package identifiers, human-confirmed mappings                                            |
| Physical safety or code compliance conclusion     | No                                                   | Validated domain rules, authoritative standards/licensing, geometry/material/load data, qualified engineer sign-off |

### 7.2 Three conclusion levels

1. **Deterministic finding**: direct record comparison or exact explicit link. Example: an active task is linked to an IFC element marked removed in a version comparison.
2. **Probabilistic inference**: evidence suggests impact but is incomplete. Example: a design change and task share discipline/location, with no exact link.
3. **Human-verified conclusion**: an authorized engineer confirms or rejects the inference. The platform records who, when, scope, and rationale.

UI and API language must preserve these levels. “Potential interference—verify in model” must never become “clash confirmed.”

## 8. Living Evidence Case Engine

The full data model and APIs are in `docs/EVIDENCE_CASE_ENGINE_DESIGN.md`. Its role in this architecture is to replace isolated alerts with a durable aggregate:

```mermaid
stateDiagram-v2
    [*] --> New
    New --> Triaged
    New --> Dismissed
    Triaged --> Investigating
    Investigating --> ActionRequired
    Investigating --> Monitoring
    ActionRequired --> Monitoring
    Monitoring --> Resolved
    Resolved --> Reopened: new material evidence
    Reopened --> Investigating
    New --> Merged
    Triaged --> Merged
    Dismissed --> Reopened: human decision or new evidence
```

An observation joins a case automatically only when deterministic identity is safe: same project, compatible issue type, and exact authoritative entity/location identifiers. Similarity generates a merge proposal, not a silent merge. A case stores claims and evidence roles (`SUPPORTS`, `CONTRADICTS`, `CONTEXT`, `INVALIDATES`) and append-only assessments, so the system can explain how its view changed.

Existing `AIInsight` rows should not be deleted or immediately replaced. During migration:

- analyzers continue producing `AIInsight` for the current review queue;
- a case observation may reference an insight as one source;
- case notifications, not individual repeated insights, become the proactive unit;
- promotion to Issue/Task remains human-controlled;
- after parity, the UI can show cases as the primary queue and insights as observations/history.

## 9. Proactive monitoring and reassessment

Reassessment is dependency-driven:

1. an evidence revision changes;
2. find claims/cases linked to that source or entity;
3. mark affected assessments stale;
4. run only relevant deterministic detectors and bounded retrieval;
5. append a new assessment;
6. notify only if the human-relevant state changed.

Reassessment triggers include source invalidation, new source revision, task status/date/dependency changes, IFC comparison completion, design-change status/response, verified field evidence, case reviewer decisions, and permission-scope changes.

Case reopening requires material evidence and a state change. Duplicate alert suppression key should be `(case_id, notification_episode, recipient_id)`, where the episode increments on first actionable state, severity-band escalation, or reopen. Rephrasing alone does not increment it.

Scheduled reconciliation is limited to:

- expired event leases and retry rows;
- cases whose evidence digest differs from their latest assessment;
- stale cached summary views;
- periodic notification relevance checks such as unresolved high-severity cases.

## 10. Explainability and human oversight

Every case assessment exposes:

- detected condition;
- why it matters and which rule/model produced it;
- supporting, contradicting, and unavailable evidence;
- source revision, location, and accessible citation;
- affected project entities;
- certainty type and calibrated confidence;
- severity (engineering consequence) and urgency (time sensitivity) separately;
- recommended next action;
- explicit `humanVerificationRequired`;
- analyzer, prompt/template, model, and software versions;
- prior assessment and what changed.

Safeguards:

- no `CONFIRMED` label is assigned by an LLM;
- no safety-critical claim without evidence and a human-verification requirement;
- deterministic values are validated after model output;
- model output is schema-validated and rejected on unknown source IDs;
- the LLM receives opaque evidence IDs and cannot invoke write tools;
- proposed Issue/Task payloads pass existing authorization and confirmation paths;
- authoritative designs, approvals, task completion, and case resolution remain human actions.

## 11. Security and data isolation

### 11.1 Verified current strength

`document_access.py` is the shared resolver for API, RAG, and AI tools. `PgVectorStore.search()` additionally requires both project scope and explicit readable source IDs. External participants receive deny-by-default document access. These properties should be reused, not reimplemented.

### 11.2 Verified derived-data gap

`AIInsight` listing checks project-level `ai.view_insights` plus IFC view (`api/ai_intelligence.py:34-49, 119-153`), but does not re-check access to every underlying source. The sources endpoint returns all `AIInsightSource` rows for the insight. Because automatic agents run with a project manager's visibility, another internal reviewer with narrower document access could receive derived text or source labels they cannot read directly. This is an architectural risk to fix before broader case summaries are enabled.

### 11.3 Target access model

- Cases are project-scoped and office-internal by default. External sharing is an explicit, audited future action, never inherited from project membership.
- Every evidence adapter implements `can_read(principal, source_revision)` using the existing domain resolver.
- A claim is shown in full only when the caller can read every evidence item used to support that assessment. Otherwise return a safe redaction such as “Additional restricted evidence exists”; do not expose title, snippet, count by sensitive category, or conclusion wording derived from it.
- A case with no readable evidence is absent, not a redacted existence leak.
- Case list fields are either non-sensitive case metadata entered for that security scope or generated from the caller's accessible evidence set.
- Permission changes are evaluated at every read. Stored access decisions are never trusted as current authority.

### 11.4 Access fingerprints and caches

A cached summary key includes:

```text
project_id
principal_id
authorization_policy_version
sorted effective permission codes
party and discipline scope
sorted readable source-revision IDs
evidence digest
summary template/model version
```

Hash this canonical representation. A role, party, discipline, share, source revision, or revocation changes the hash, so a broader cached answer cannot be served to a narrower principal. Cache entries carry TTL and are evicted by permission/source events. Logs store the hash, not the full readable-ID list.

### 11.5 Prompt injection and sensitive logs

Uploaded text is untrusted data. It is never concatenated as system/developer instructions. Use clear data delimiters, an instruction hierarchy that explicitly ignores instructions inside evidence, schema-constrained output, source-ID allow-lists, and post-generation validation. The reasoning model has no write tools or credentials. Suspicious instruction-like text is retained as evidence but flagged and excluded from control fields.

Logs and traces contain IDs, counts, hashes, timings, model name, and redacted error codes—not full document text, prompts, commercial values, personal data, tokens, storage keys, or generated summaries unless a separately protected diagnostic mode is explicitly enabled.

### 11.6 Background authorization

For the MVP, preserve the existing active assigned project-manager principal and record its authorization fingerprint at execution. Re-check authority when the job actually runs, not only when queued. Skip if no accountable principal exists. Long term, a dedicated project-scoped automation principal may be used only if an administrator explicitly grants its permissions; never use a global superuser.

## 12. Cost, performance, and observability

### 12.1 Existing measurements

- `AIProviderCall` can store project, correlation, reason, provider, model, latency, success, tokens, and metadata.
- Index embeddings record latency and input tokens.
- Agent runs record duration and tool calls.
- IFC and ingestion jobs store duration/status/failure fields.

### 12.2 Missing measurements

- query-embedding calls and tokens;
- RAG answer input/output tokens and latency in `AIProviderCall`;
- reranking latency and candidate counts;
- extraction/OCR duration and confidence distribution;
- event queue delay, handler duration, attempts, and dead letters;
- observation/case match duration and match decision;
- per-event and cumulative per-case provider usage;
- cache hit/miss/stale reasons;
- repeated analysis avoided by evidence digest;
- notification delivery, review, dismissal, and time-to-triage.

### 12.3 Trace model

Use one correlation chain:

```text
business operation -> domain event -> handler receipt -> observation
-> case assessment -> provider call(s) -> notification -> human review
```

Every provider call records `event_id`, `case_id`, `assessment_id`, operation (`embed`, `extract_claims`, `rerank`, `verify_claim`, `summarize`), input/output tokens if reported, latency, success, cache key hash, and evidence count. Monetary cost is computed from deployment-configured price tables outside the immutable event record; never hard-code prices in architecture or historical rows.

### 12.4 Cost controls

1. exact deterministic prefilters and authoritative links;
2. incremental source revisions, not full-project reanalysis;
3. batch embeddings and OCR pages;
4. evidence-digest caches;
5. cheap lexical+dense retrieval before reranking;
6. LLM invocation only for unresolved bounded questions;
7. per-project/day and per-case budgets with graceful `DEFERRED_BUDGET` state;
8. maximum passages/tokens/claims per assessment;
9. debounce bursts after commit;
10. stop when deterministic evidence is sufficient.

No actual latency, token, or currency figures are claimed here. They must be measured in the evaluation plan.

## 13. Architectural alternatives

| Criterion                      | Modular event-driven pipeline                    | Coordinated multi-agent system                                   | Recommended hybrid                                                    |
| ------------------------------ | ------------------------------------------------ | ---------------------------------------------------------------- | --------------------------------------------------------------------- |
| Existing-code fit              | High: reuses DomainEvent, rules, RAG, IFC, jobs  | Medium: five agents exist, but are synchronous bounded analyzers | Highest: pipeline control with existing analyzers as optional modules |
| Complexity                     | Moderate and explicit                            | High; planning, memory, inter-agent protocols, loop control      | Moderate; LLM used only where measurable                              |
| Reliability                    | High with outbox, receipts, idempotent handlers  | Lower; nondeterministic sequences and partial failures           | High; deterministic core, contained probabilistic steps               |
| Latency/cost                   | Predictable; cheap rules first                   | Potential repeated calls and tool use                            | Selective and budgeted                                                |
| Explainability                 | Strong handler/observation lineage               | Harder to attribute emergent chains                              | Strong claim/evidence lineage                                         |
| Security                       | Static handlers and source resolvers             | Larger tool/prompt attack surface                                | Small LLM surface, no autonomous writes                               |
| Maintainability/testing        | Modules test independently                       | Many state combinations and conversation paths                   | Independent modules plus contract tests                               |
| Graduation-project suitability | Strong but can appear “workflow-heavy”           | Visually impressive but risky and difficult to validate          | Best balance: proactive AI value with rigorous engineering            |
| Long-term scale                | Scales by handlers/workers and source partitions | Scaling coordination increases cost                              | Scales pipeline first; specialized analyzers can be added             |

**Decision:** hybrid event-driven architecture. Do not make agents the scheduler, memory, or case store. The existing agents may emit normalized observations, but routing, matching, authorization, retries, and lifecycle remain deterministic services.

## 14. Architecture decision records

### ADR-001 — PostgreSQL transactional outbox before a broker

- Decision: evolve `domain_events` into a post-commit outbox with durable handler receipts.
- Why: PostgreSQL, advisory locks, and scheduled sweeps already exist; there is no broker in the repository.
- Consequence: minimal operational expansion; later broker publication can consume the same outbox.

### ADR-002 — Evidence Cases are the durable aggregate

- Decision: cases own lifecycle, observations, claims, evidence, assessments, and notification episodes.
- Why: `AIInsight` is a mutable single finding, not a longitudinal issue.
- Consequence: existing insights remain compatible observations during migration.

### ADR-003 — Deterministic checks precede LLM reasoning

- Decision: exact record comparison and authoritative relationships run first.
- Why: lower cost, reproducibility, clearer confidence, and stronger safety.
- Consequence: LLM use is narrower and easier to evaluate.

### ADR-004 — Current pgvector remains the vector store

- Decision: retain `PgVectorStore`/HNSW and add hybrid retrieval around it.
- Why: it is implemented, project-scoped, permission-aware, and tested.
- Consequence: no new vector database or graph database in the MVP.

### ADR-005 — No RAPTOR/GraphRAG without benchmark evidence

- Decision: defer both behind explicit evaluation gates.
- Why: current evidence is synthetic and does not demonstrate a production deficit or advantage.
- Consequence: limited experiments remain possible without architecture commitment.

### ADR-006 — Per-principal derived views

- Decision: summaries/caches are keyed by current access fingerprint and evidence digest.
- Why: a manager-derived summary can otherwise leak restricted evidence to a narrower reviewer.
- Consequence: permission changes invalidate derived views; no universal summary is assumed safe.

### ADR-007 — Human authority is invariant

- Decision: AI never approves engineering changes, edits authoritative models, completes work, or closes safety-critical cases.
- Why: repository policy and domain risk require accountable human decisions.
- Consequence: recommendations use existing review/promotion APIs.

## 15. End-to-end example

1. A new IFC revision finishes processing and commits `IFC_REVISION_CREATED`.
2. The event worker claims the committed event; the IFC change observer reads the existing comparison and change records.
3. It finds an exact `IFCEntityLink` from a removed element to an in-progress task. This is a deterministic observation: “linked element removed; linked task active.” It does **not** claim the built work is wrong.
4. The matcher searches open cases in the same project with the same issue type, IFC GlobalId/model group, and task ID. Exact identifiers update one case; otherwise a new case is created.
5. The case assessment records supporting sources (comparison, change record, task, entity link), uncertainty, severity, urgency, and “engineering review required.” No LLM is required.
6. A relevant design change later says the element removal was approved. The event adds evidence, reassesses the case, and may lower urgency while preserving history.
7. A reviewer confirms the impact, assigns an owner, and promotes an action through the existing Issue/Task path. The case references that work item.
8. When the task scope is updated or the new model/task link is confirmed, reassessment proposes resolution. Only a permitted human resolves the case.

## 16. Integration map

| Target component | Reuse                                                               | Change/add                                                              |
| ---------------- | ------------------------------------------------------------------- | ----------------------------------------------------------------------- |
| Event ingestion  | `DomainEvent`, existing emit sites                                  | Outbox-only emit, leases, handler receipts, retry/dead-letter worker    |
| Evidence         | `DocumentChunk`, `AIInsightSource`, IFC facts, tasks/design changes | Source revisions, extraction artifacts, claim/evidence links            |
| Retrieval        | `PgVectorStore`, `document_access`, knowledge router                | Lexical index, fusion, reranker, claim citations                        |
| Detection        | Domain rules, five analyzers, IFC comparison/interference           | Observation contract and versioned detector registry                    |
| Correlation      | IFC entity links, task dependencies                                 | Case matcher and merge proposals                                        |
| Persistence      | `AIInsight`, issues/tasks                                           | New Evidence Case tables; insights referenced during transition         |
| Authorization    | `effective_permissions`, document access, IFC policy                | Case permissions, evidence adapters, access fingerprints                |
| Notification     | `notification_service`, push/realtime                               | Case episodes and escalation/reopen semantics; unique dedupe constraint |
| UI               | AI Intelligence queue, source component                             | Case list/detail/timeline, claim/evidence views, merge review           |
| Observability    | AIProviderCall, AgentRun, job records                               | Event/case trace IDs, query/answer/rerank/OCR metrics and budgets       |

## 17. References

- RAPTOR: <https://arxiv.org/abs/2401.18059>
- GraphRAG paper: <https://arxiv.org/abs/2404.16130>
- Microsoft GraphRAG overview: <https://microsoft.github.io/graphrag/index/overview/>
- Secure retrieval guidance used as supporting context: <https://learn.microsoft.com/en-us/security/zero-trust/catalog-ai-defense-capabilities/input-context-retrieval-hygiene>

These references describe techniques and risks; they do not provide evidence that either architecture improves Constrix. That decision remains benchmark-gated.
