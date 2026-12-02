# Evidence Case Engine Design

Status: proposed; no schema or production code has been changed  
Companion architecture: `docs/PROACTIVE_AI_ARCHITECTURE.md`

## 1. Purpose

An Evidence Case is the persistent record of one engineering concern as its evidence changes. It is not an alert, an LLM conversation, an issue, or a copy of an `AIInsight`.

A case answers:

- What engineering concern are we tracking?
- Which observations were grouped into it, and why?
- Which claims are supported, contradicted, unresolved, or human-confirmed?
- Which source revisions support each claim?
- Who owns review and what is the current lifecycle state?
- What changed since the previous assessment?
- What can this caller safely see?
- Which human action, if any, followed from it?

## 2. Existing primitives to reuse

| Existing primitive | Reuse | Limitation the case engine addresses |
|---|---|---|
| `AIInsight` (`app/models/ifc.py`) | Existing finding/observation and current review queue | One mutable finding, no longitudinal aggregate, claim model, merge/split, owner, or assessment history |
| `AIInsightSource` (`app/models/collaboration.py`) | Source-reference migration aid and invalidation pattern | No source FK, access envelope, claim link, full revision snapshot, or append-only history |
| `DomainEvent` | Reassessment trigger and correlation root | Currently processed inline and not a durable handler queue |
| `AgentRun` | Analyzer provenance | Agent-centric, not case-centric |
| `IFCEntityLink` | Authoritative relation for matching and impact | Covers IFC-to-entity only; some links are inferred or unconfirmed |
| `IFCChangeRecord`, `IFCComparison` | Exact revision evidence | Engineering consequence still needs review |
| `TaskDependency`, CPM service | Schedule facts | Data quality and maintained dependencies require validation |
| `DesignChange` | Current RFI/change record | No full correspondence thread or versioned response model |
| `Issue` and `Task` | Human work created after review | Should not be duplicated as the AI case itself |
| Notification service | Delivery, push, realtime, priorities | Current “one notification forever” key is too coarse for case escalation/reopen |
| RBAC/document access/IFC policy | Current authorization truth | Derived summaries need evidence-aware access checks and access fingerprints |

## 3. Aggregate boundary

```mermaid
erDiagram
    ENGINEERING_CASE ||--o{ CASE_OBSERVATION : contains
    ENGINEERING_CASE ||--o{ CASE_CLAIM : asserts
    ENGINEERING_CASE ||--o{ CASE_ENTITY_LINK : affects
    ENGINEERING_CASE ||--o{ CASE_ASSESSMENT : assessed_as
    ENGINEERING_CASE ||--o{ CASE_TRANSITION : transitions
    ENGINEERING_CASE ||--o{ CASE_NOTIFICATION_EPISODE : notifies
    CASE_CLAIM ||--o{ CASE_CLAIM_EVIDENCE : supported_by
    EVIDENCE_REVISION ||--o{ CASE_CLAIM_EVIDENCE : cited_by
    CASE_OBSERVATION ||--o{ OBSERVATION_EVIDENCE : based_on
    EVIDENCE_REVISION ||--o{ OBSERVATION_EVIDENCE : cited_by
    ENGINEERING_CASE ||--o{ CASE_MERGE_PROPOSAL : source
    ENGINEERING_CASE ||--o{ CASE_SUMMARY_VIEW : rendered_as
```

The case aggregate owns state transitions and the current derived assessment. Evidence revisions and project entities remain independently authoritative. An Issue or Task is linked work, not a child record owned by the case.

## 4. Proposed data model

Names below are proposals for a future migration. They are documented here only.

### 4.1 `engineering_cases`

| Column | Purpose |
|---|---|
| `id` UUID | Stable identity |
| `project_id` FK, indexed | Hard tenant boundary |
| `case_code` | Human-friendly per-project identifier, e.g. `EC-0042` |
| `case_type` | Controlled taxonomy: `MODEL_CHANGE_IMPACT`, `DOCUMENT_CONFLICT`, `SCHEDULE_RISK`, `RFI_CONTRADICTION`, `FIELD_RECORD_CONFLICT`, `POTENTIAL_MODEL_INTERFERENCE`, etc. |
| `title` | Human-editable safe title; generated title must be access-scoped |
| `status` | `NEW`, `TRIAGED`, `INVESTIGATING`, `ACTION_REQUIRED`, `MONITORING`, `RESOLVED`, `DISMISSED`, `MERGED` |
| `certainty` | Current assessment class: `FACT`, `DETECTED`, `INFERRED`, `UNCERTAIN`, `HUMAN_VERIFIED` |
| `severity` | Engineering consequence: `INFO`, `LOW`, `MEDIUM`, `HIGH`, `CRITICAL` |
| `urgency` | Time sensitivity, separate from consequence |
| `confidence` | Calibrated score for current machine assessment; not used for human truth |
| `owner_user_id` | Accountable human; nullable until triage |
| `created_by_kind`, `created_by_id` | `DETECTOR`, `USER`, `IMPORT`; detector/version or user |
| `current_assessment_id` | Pointer to latest append-only assessment |
| `notification_episode` | Increments only on material actionable transition/escalation/reopen |
| `security_scope` | Initially `OFFICE_INTERNAL`; future explicit scopes only |
| `opened_at`, `resolved_at`, `last_evidence_at`, `last_assessed_at` | Lifecycle timing |
| `row_version` | Optimistic concurrency |
| timestamps | Audit support |

Constraints:

- unique `(project_id, case_code)`;
- `project_id` is included in every child FK strategy or checked at service boundary;
- merged cases point to `merged_into_case_id` in the same project;
- only permitted transitions are accepted by a transition service;
- no LLM is allowed to set `HUMAN_VERIFIED`.

### 4.2 `evidence_revisions`

This is a normalized reference and snapshot envelope, not a copy of every source.

| Column | Purpose |
|---|---|
| `id` | Evidence revision ID |
| `project_id` | Tenant boundary |
| `source_type`, `source_id` | Document, ingested file, chunk, task, design change, issue, field submission, IFC version/change/finding, message, AI insight |
| `source_revision` | Row version, file checksum, IFC revision, message version, or explicit revision token |
| `source_snapshot_hash` | Canonical hash of fields actually used |
| `extraction_version` | Parser/OCR/claim-extractor version |
| `occurred_at`, `captured_at` | Source time vs system capture time |
| `validity` | `CURRENT`, `SUPERSEDED`, `REVOKED`, `DELETED`, `REJECTED` |
| `authority_level` | `AUTHORITATIVE`, `APPROVED`, `HUMAN_REPORTED`, `UNVERIFIED`, `DERIVED` |
| `locator_json` | Page, paragraph, table/cell range, GlobalId, storey/space, field path |
| `content_digest` | Integrity and cache invalidation; not raw sensitive text |
| `security_label` | Internal classification, not a substitute for live RBAC |

Raw content remains in its existing authoritative table/storage. A resolver loads it only after current authorization.

### 4.3 `case_observations`

An observation is one detector output before or after matching.

| Column | Purpose |
|---|---|
| `id`, `project_id`, `case_id` | Identity and optional assignment |
| `observation_type` | Versioned detector output code |
| `detector_name`, `detector_version` | Reproducibility |
| `trigger_event_id`, `handler_receipt_id` | End-to-end provenance |
| `idempotency_key` | Unique per project/detector/semantic occurrence |
| `certainty`, `severity`, `urgency`, `confidence` | Observation-level assessment |
| `summary` | Short statement, treated as derived data |
| `facts_json` | Schema-validated facts and entity IDs; no unbounded reasoning trace |
| `match_status` | `UNMATCHED`, `AUTO_LINKED`, `PROPOSED`, `HUMAN_LINKED`, `REJECTED` |
| `match_explanation_json` | Features, hard gates, candidate scores, selected rule |
| timestamps | History |

Unique `(project_id, idempotency_key)` provides exactly-once effects under at-least-once event processing.

### 4.4 `observation_evidence`

Many-to-many observation provenance:

- `observation_id`, `evidence_revision_id`;
- role: `TRIGGER`, `SUPPORTS`, `CONTRADICTS`, `CONTEXT`;
- exact cited locator/span hash;
- retrieval rank/score and relation path when applicable;
- `required_for_observation` boolean.

### 4.5 `case_claims`

| Column | Purpose |
|---|---|
| `id`, `case_id`, `project_id` | Scope |
| `claim_key` | Stable semantic key, e.g. `linked_task_scope_changed` |
| `claim_text` | Current human-readable wording; access-scoped views may replace it |
| `claim_type` | `FACT`, `DETECTED`, `INFERENCE`, `RECOMMENDATION`, `QUESTION` |
| `origin` | `RULE`, `LLM`, `HUMAN` |
| `support_state` | `SUPPORTED`, `PARTIALLY_SUPPORTED`, `CONTRADICTED`, `UNSUPPORTED`, `STALE`, `WITHDRAWN`, `HUMAN_CONFIRMED` |
| `confidence` | Calibrated machine score; null is valid |
| `human_verified_by_id`, `human_verified_at` | Required for `HUMAN_CONFIRMED` |
| `current_revision` | Monotonic claim revision |
| timestamps | History |

Claim text revisions should be append-only in `case_claim_revisions` if wording, support, or scope changes. Do not overwrite the earlier statement used in an assessment.

### 4.6 `case_claim_evidence`

This is the key explainability relation:

- claim revision;
- evidence revision;
- role: `SUPPORTS`, `CONTRADICTS`, `CONTEXT`, `INVALIDATES`;
- support method: exact rule, numeric comparison, relation path, retrieval+verifier, or human judgment;
- cited span/field locator;
- verification state and verifier version;
- access-critical flag indicating that the claim cannot be rendered without this evidence.

### 4.7 `case_entity_links`

Links the case to project entities without pretending they are evidence:

- entity type/id and project;
- relation: `AFFECTS`, `LOCATED_AT`, `BLOCKS`, `SUPERSEDES`, `RELATED_WORK`, `RESULTED_IN`;
- link source: explicit user, authoritative table, deterministic rule, inferred;
- confidence and confirmation state;
- stable external identifier when available: task code, IFC GlobalId + model group, design-change code.

Exact confirmed links can drive automatic matching. Inferred links cannot silently merge cases.

### 4.8 `case_assessments`

Append-only snapshot of “what the system concluded at this time”:

- `case_id`, sequence number;
- trigger event and reassessment reason;
- evidence-set digest;
- previous assessment ID;
- supported/contradicted/uncertain claim IDs;
- severity, urgency, certainty, confidence;
- recommended action and `human_verification_required`;
- detector/prompt/model/retrieval versions;
- latency, provider-call IDs, estimated/measured usage fields;
- access-independent structured result only. User-facing prose belongs in scoped summary views.

### 4.9 `case_transitions`

Append-only audit:

- from/to status;
- actor kind/id;
- reason code and note;
- assessment/evidence that justified the transition;
- timestamp and correlation ID.

### 4.10 `case_merge_proposals`

| Field | Purpose |
|---|---|
| source and target case | Same-project enforced |
| feature values | Entity overlap, location, type, time, text similarity, explicit links |
| hard-gate result | Why merge is or is not permitted |
| score/model version | Reproducibility, not authority |
| status/reviewer | `PENDING`, `ACCEPTED`, `REJECTED`, `EXPIRED` |
| reason | Human and machine explanation |

Merging never deletes history. The source becomes `MERGED`, points to the target, and all prior assessments remain addressable.

### 4.11 `case_summary_views`

Optional cache for safe user-facing text:

- `(case_id, principal_id, access_fingerprint, evidence_digest, template_version, model_version)` unique;
- title, summary, visible claim IDs, visible evidence revision IDs;
- `incomplete_due_to_restrictions`;
- created/expires timestamps.

This cache is expendable. The source-of-truth is the case/claim/evidence graph plus current authorization.

## 5. Case identity and matching

### 5.1 Hard gates

An observation cannot automatically join a candidate case unless all are true:

1. same `project_id`;
2. case is not merged/dismissed unless explicit reopen policy applies;
3. compatible case-type family;
4. security scope is compatible;
5. no known mutually exclusive entity identity (different IFC model group for an identity-dependent case, different task for a task-specific conflict, different location when location is defining);
6. no human “do not merge” decision for this pair/pattern.

Cross-project matching is forbidden even if titles or external codes are identical.

### 5.2 Deterministic automatic match

Auto-link only on a versioned deterministic identity rule, for example:

- same issue type + same task ID + same IFC model group/GlobalId;
- same requirement key + same governing-document family + same location/package;
- same design-change ID + same unresolved response question;
- explicit human-confirmed entity links intersect and the case type is compatible;
- same upstream event/idempotency key already produced the observation.

These rules are explainable and testable. They do not require a numeric similarity threshold.

### 5.3 Probabilistic candidate match

For remaining observations, calculate features but produce a proposal:

- exact/normalized entity overlap;
- confirmed relation path length;
- discipline/package/location overlap;
- temporal proximity and overlapping active period;
- issue taxonomy compatibility;
- lexical/embedding similarity of evidence-backed claim keys;
- contradicting identifiers and human rejections.

The score is not itself evidence. Thresholds for “show proposal” and any future “auto-match” must be calibrated on labeled observation-to-case assignments. Until that dataset exists, similarity only ranks proposals.

### 5.4 Avoiding false merges

- Location and stable entity IDs outweigh prose similarity.
- “Concrete grade conflict” on two different slabs is two cases even if wording is identical.
- A recurring systemic case may link local cases through `RELATED_TO`; it does not absorb them automatically.
- One observation can be context for several cases but has one primary assignment.
- Reviewers can split a case; split preserves source observation and transition history.
- A rejected merge becomes a negative label for evaluation, not a global rule without review.

## 6. Claims, evidence, and confidence

### 6.1 Evidence authority

Suggested authority order for conflict resolution, configurable per case type:

1. human-approved authoritative design/specification revision;
2. approved design change/instruction;
3. current structured project record;
4. verified field evidence;
5. unverified report/correspondence;
6. derived AI observation/summary.

This ordering does not automatically decide engineering truth. It selects which conflicts deserve escalation and explains why.

### 6.2 Claim rules

- Every non-question machine claim has at least one evidence link.
- A claim that uses a number/date/code must cite the exact field/span and pass deterministic validation.
- Contradicting evidence is stored, not omitted to simplify the summary.
- Confidence is calibrated by claim type and detector; it is never a substitute for source authority.
- `HUMAN_CONFIRMED` requires authenticated user, permission, timestamp, and note.
- New contradictory evidence changes support state through a new assessment; it does not erase the prior state.

## 7. Lifecycle and transition policy

| From | Allowed to | Actor/condition |
|---|---|---|
| `NEW` | `TRIAGED`, `DISMISSED`, `MERGED` | Authorized reviewer; deterministic duplicate merge may propose only |
| `TRIAGED` | `INVESTIGATING`, `ACTION_REQUIRED`, `MONITORING`, `DISMISSED`, `MERGED` | Reviewer/owner |
| `INVESTIGATING` | `ACTION_REQUIRED`, `MONITORING`, `RESOLVED`, `DISMISSED` | Owner/reviewer; resolution requires note |
| `ACTION_REQUIRED` | `MONITORING`, `RESOLVED` | Authorized human after action linkage/review |
| `MONITORING` | `ACTION_REQUIRED`, `RESOLVED` | New evidence or human review |
| `RESOLVED` | `REOPENED` (represented as `INVESTIGATING` plus transition reason) | Material new evidence or authorized human |
| `DISMISSED` | `INVESTIGATING` | New evidence or explicit human reversal |
| `MERGED` | none, except administrative unmerge procedure | Never used as active case |

Machine processing may create a `NEW` case, append evidence/assessment, propose severity/urgency, and recommend reopen. It cannot set `RESOLVED`, `DISMISSED`, `HUMAN_CONFIRMED`, approve an engineering change, or apply an authoritative project mutation.

## 8. Reassessment algorithm

```text
on EvidenceChanged(source_revision):
  affected_claims = claim links referencing source/entity/dependency
  affected_cases = distinct cases(affected_claims, related entity links)
  for case in affected_cases:
    lock case
    current_readable_evidence = resolve project evidence under analysis principal
    if digest == latest_assessment.digest: stop
    run deterministic checks
    retrieve only unresolved evidence needs
    invoke bounded LLM step only if configured and necessary
    verify claim-source links
    append assessment
    update current case projection
    if material notification state changed: open notification episode
```

Material changes:

- new supported high-consequence claim;
- severity/urgency crosses a calibrated band;
- contradictory evidence changes the recommended decision;
- resolved/dismissed case receives new material evidence;
- required action becomes overdue;
- permission change invalidates a summary cache, but does not itself notify about engineering content.

## 9. Permissions and derived-data safety

### 9.1 Proposed permissions

- `ai.view_cases`: see cases whose evidence view is non-empty;
- `ai.triage_case`: assign owner, type, severity/urgency, and status within policy;
- `ai.review_case`: verify/reject claims and merge/split proposals;
- `ai.promote_case`: create Issue/Task through existing controlled services;
- `ai.configure_automation`: enable handlers, budgets, and project automation principal;
- `ai.audit_cases`: inspect processing metadata and redacted traces.

External participants receive none by role inheritance. Future external case sharing is explicit per case and evidence-safe.

### 9.2 Read algorithm

1. require project access and `ai.view_cases`;
2. load case metadata by project ID;
3. resolve every linked evidence revision through its domain access adapter;
4. omit the case if the caller can read no evidence and no explicitly shared safe case record;
5. expose only claims whose required evidence is readable;
6. generate or load the summary for the exact access fingerprint/evidence digest;
7. return redaction metadata without revealing hidden titles/snippets or sensitive counts;
8. audit high-risk access if policy requires.

Permission checks happen at read time even when a cached view exists. Cache key equality is defense in depth, not authority.

### 9.3 Access adapters

| Source | Resolver |
|---|---|
| Document | existing `assert_document_readable` / readable query |
| Ingested file/chunk | existing `assert_ingested_file_readable`; chunk inherits source |
| IFC evidence | existing `can_ifc`, project/version match |
| Task/schedule | existing project/task scope and permission checks |
| Design change/issue/site report/field evidence | existing domain permissions and discipline/work scope |
| AI insight | `ai.view_insights` plus recursive checks on underlying sources before rendering derived text |
| Message/correspondence | conversation participant and project policy; not implemented today |

## 10. Proposed API contracts

All routes are under `/projects/{project_id}/evidence-cases` and use camelCase wire fields consistently with existing schemas.

### 10.1 List cases

`GET /projects/{project_id}/evidence-cases?status=&type=&severity=&ownerId=&cursor=`

```json
{
  "items": [
    {
      "id": "uuid",
      "caseCode": "EC-0042",
      "caseType": "MODEL_CHANGE_IMPACT",
      "title": "Active task may be affected by removed model element",
      "status": "ACTION_REQUIRED",
      "certainty": "DETECTED",
      "severity": "HIGH",
      "urgency": "IMPORTANT",
      "confidence": 0.9,
      "ownerUserId": "uuid",
      "lastEvidenceAt": "timestamp",
      "humanVerificationRequired": true,
      "visibleEvidenceCount": 4,
      "restrictedEvidencePresent": false,
      "rowVersion": 7
    }
  ],
  "nextCursor": null
}
```

Use cursor pagination because new event-driven cases can arrive while a reviewer pages.

### 10.2 Case detail

`GET /projects/{project_id}/evidence-cases/{case_id}`

Returns current accessible summary, claims, entity links, assessment delta, owner, and allowed transitions. Hidden evidence never contributes visible prose.

### 10.3 Evidence timeline

`GET /projects/{project_id}/evidence-cases/{case_id}/timeline`

Returns transitions, assessments, observation additions, evidence supersession, and human decisions. Raw evidence content is fetched through existing domain endpoints, not copied into the timeline.

### 10.4 Triage/update

`PATCH /projects/{project_id}/evidence-cases/{case_id}`

```json
{
  "rowVersion": 7,
  "ownerUserId": "uuid",
  "status": "INVESTIGATING",
  "severity": "HIGH",
  "urgency": "IMPORTANT",
  "note": "Structural engineer reviewing revision R12."
}
```

The server enforces transitions and optimistic concurrency. Human severity overrides are recorded, not silently overwritten by reassessment.

### 10.5 Verify a claim

`POST /projects/{project_id}/evidence-cases/{case_id}/claims/{claim_id}/review`

```json
{
  "decision": "CONFIRM|REJECT|NEEDS_MORE_EVIDENCE",
  "note": "Required engineering rationale",
  "evidenceRevisionIds": ["uuid"]
}
```

### 10.6 Reassess

`POST /projects/{project_id}/evidence-cases/{case_id}/reassess`

Returns `202` with a durable job/handler receipt. Requires review permission and is idempotent by client request ID. It does not imply the result changed.

### 10.7 Merge proposal

- `GET /{case_id}/merge-proposals`
- `POST /{case_id}/merge-proposals/{proposal_id}/decision`

Acceptance locks both cases, rechecks project/type/status, records the reviewer and reason, moves links through append-only association records, and marks the source `MERGED`.

### 10.8 Promote to work

- `POST /{case_id}/create-issue`
- `POST /{case_id}/create-task`

Reuse the existing authorization and service logic currently used by `AIInsight`. The response links the created entity; it does not auto-resolve the case.

## 11. Integration with existing insights and notifications

### 11.1 Insights

Migration phases:

1. add `AI_INSIGHT` as an evidence source type and observation origin;
2. existing analyzers create/update insights as today and also emit normalized observations;
3. the case engine groups observations; the current review queue may link to the case;
4. after UI/API parity, cases become primary and insights remain immutable observation/audit records or are replaced by the observation table for new detectors.

Do not copy `AIInsight.evidence_json` blindly. Resolve each source, create evidence revisions, and reject unknown or cross-project IDs.

### 11.2 Notifications

Notification key:

```text
evidence-case:{case_id}:episode:{notification_episode}:recipient:{user_id}
```

An episode opens on first actionable review, severity/urgency escalation, or reopen. New evidence that does not alter actionability updates the case silently. The database should enforce unique `(user_id, dedupe_key)` where the key is non-null to close the current race in application-only deduplication.

Recipients are resolved from current permissions, case discipline/location/entity ownership, and project responsibility. External participants are excluded unless an explicit share policy is implemented later.

## 12. Auditability and retention

Audit records must answer:

- which event and handler created the observation;
- which source revisions were read;
- whose authority allowed the read;
- which detector/model/prompt/retrieval version ran;
- what claims changed and why;
- who reviewed, merged, split, promoted, resolved, or reopened;
- whether evidence was later revoked/deleted and which assessment became stale.

Do not store hidden chain-of-thought. Store structured features, rules fired, citations, model output schema, and concise rationale sufficient to reproduce the decision.

Case deletion should generally be archival. Project deletion follows existing project cascade/retention policy. Source deletion preserves tombstone revision metadata and invalidates dependent assessments without retaining forbidden raw content.

## 13. Failure handling

- Observation insert and case update occur in one transaction per handler effect.
- Unique observation idempotency keys make retry safe.
- Case row lock/row version prevents lost reassessments.
- Provider failure leaves the case with prior valid assessment plus `REASSESSMENT_FAILED`; it does not erase evidence.
- A missing/revoked source marks dependent claims stale and queues reassessment.
- If only restricted evidence remains, user-facing scoped summaries are invalidated immediately.
- Merge failure leaves both cases active; no partial relation movement.

## 14. MVP subset of this design

Implement only:

- `engineering_cases`;
- `case_observations`;
- `evidence_revisions` and observation evidence;
- `case_entity_links`;
- `case_assessments`;
- `case_transitions`;
- notification episodes;
- exact deterministic match for `(project, MODEL_CHANGE_IMPACT, task_id, IFC model group + GlobalId)`;
- list/detail/triage/timeline APIs;
- an IFC-revision-to-active-task detector;
- permission-safe evidence reads.

Defer claim extraction, probabilistic matching, merge UI, OCR, hybrid retrieval, LLM summaries, and external sharing. The MVP can prove a living case without pretending to solve the entire engineering domain.
