# Constrix Diagram Technical Reference

This file is the audit reference for the official updated diagram numbering supplied by the user. It is based on the current working tree (which contains pre-existing modified and untracked files). Source line citations are repository-relative and 1-based. Claims below are code/configuration verified; no manual API, browser, mobile, worker, or external provider tests were run.

**Schema limit:** importing SQLAlchemy models registered 83 tables and mapper configuration succeeded. Live PostgreSQL introspection failed with `OperationalError`; Docker Desktop daemon was unavailable. Therefore schema details are current ORM metadata, not verified live DB schema or migration-head state. No secret values are included.

Official mapping: 1 CON-01, 2 CTX-01, 3 ARC-01, 4 ARC-02; 5–9 UC-01…05; 10–13 DFD-01…04; 14–20 ACT-01…07; 21–25 SEQ-01…05; 26–30 ER-01…05; 31–32 CLS-01…02; 33–34 STM-01…02; 35 DEP-01. Preliminary repository diagrams have a different numbering and are not authoritative.

## 1. Actual System Architecture

- Web: React 19/TypeScript/Vite, built and served by Nginx 1.27 Alpine. Browser uses HTTP REST `/api/v1` and SSE. See `frontend/package.json`, `frontend/Dockerfile`, `frontend/src/services/axios.ts`, `frontend/src/services/realtime/eventStream.ts`.
- Mobile: Flutter app (`construction_field`), Dio, Riverpod, secure storage, audio recording, Firebase Messaging/local notifications. It is not a Compose application service; `flutter-tools` is optional CI tooling. See `mobile_app/pubspec.yaml`, `lib/core/network/api_client.dart`, `lib/main.dart`, Compose.
- Backend: FastAPI, SQLAlchemy sync sessions, PostgreSQL dialect, Alembic; API router mounted at `/api/v1`. OAuth2 bearer JWT; only avatars are public static files, while sensitive files use authenticated downloads. See `backend/app/main.py:1-124`, `backend/app/api/__init__.py`, `backend/app/db/database.py`.
- Worker: same backend image, separate `python -m app.worker` Compose service. Durable PostgreSQL jobs cover IFC parse/geometry, ingestion, RAG indexing, agent/domain-event handling and push. API lifespan also starts scheduler, PostgreSQL realtime listener and optionally embedded runner. See `docker-compose.yml`, `backend/app/worker.py`, `backend/app/services/jobs/handlers.py`, `main.py`.
- Database: PostgreSQL 15 pgvector image, persistent `postgres_data`; 83 ORM tables. No separate vector server or broker. `DocumentChunk` stores vectors. See `backend/app/models/__init__.py`, `document_chunk.py`.
- Boundaries/protocols: REST JSON, multipart upload, OAuth2 password form, bearer JWT, SSE `text/event-stream` with ticket, PostgreSQL SQL transactions/pgvector cosine search/`LISTEN NOTIFY`, external HTTPS provider APIs and SMTP if configured. No WebSocket or Redis/RabbitMQ Compose service.
- External integrations: OpenAI-compatible API (embeddings/RAG/voice), FCM push and SMTP password reset are configuration dependent. MCP REST/protocol surface exists but disabled by default. `PUSH_ENABLED=false`, `MCP_ENABLED=false`, `AGENT_AUTO_ANALYSIS_ENABLED=false`, `IFC_AI_ANALYSIS_ENABLED=false` defaults. RAG is false in settings but Compose supplies true by default. Voice command routes require `VOICE_FEATURE_ENABLED`. IFC/geometry/comparison/coordination switches default true. Defaults do not prove deployment runtime state. See `backend/app/core/config.py`, Compose, `services/rag/{embeddings,answering}.py`, `services/push/fcm.py`.
- Explicitly limited: drawing files are stored/downloadable without geometry/layer extraction; images are evidence with no OCR/vision. `services/ingestion/processors/misc.py:35-123`.

## 2. Database Schema

All table and column metadata, types, nullability, PK, FK and unique constraints for **83 current ORM tables** are listed in the companion generated appendix below. Common inherited fields: `id UUID NOT NULL PK`, `created_at TIMESTAMP WITH TIME ZONE NOT NULL`, `updated_at TIMESTAMP WITH TIME ZONE NOT NULL` (`models/mixins.py:1-37`). Foreign-key child→parent is many-to-one per row; parent may have zero or many children unless unique FK. Junctions include `task_assignees` (composite PK task/user), `role_permissions`, `user_disciplines`, `project_member_disciplines`, `design_change_affected_disciplines`, `conversation_participants`, `site_visit_participants`, `field_submission_photos`, `photo_category_assignments`, `document_party_shares`, `project_members`, and `project_consultant_reviewers`. `task_dependencies` is directed self-edge; IFC/entity and audit `entity_type/entity_id` pairs are polymorphic and not FK-enforced.

Groups follow the user’s five ER diagrams: Identity and Access Control; Project Planning and Management; Document and Knowledge Management; BIM and Engineering Coordination; Field Execution, Collaboration, and AI Records. Alembic history is in `backend/alembic/versions`; `e1a9c3d5f720_remove_legacy_role_model.py` removes legacy role columns/table and makes `org_role_id` non-null. Current migrations were not applied/inspected against runtime DB.

### Schema inventory

| Group | Tables (exact ORM table names) |
|---|---|
| Identity and Access Control | users, companies, engineer_profiles, roles, role_permissions, organization_memberships, disciplines, user_disciplines, project_parties, project_member_disciplines, document_party_shares, consultant_engineer_scopes, user_permission_overrides, password_reset_tokens, revoked_tokens, otp_challenges, step_up_grants, mcp_client_tokens, rate_limit_hits, audit_logs |
| Project Planning and Management | projects, project_members, project_consultant_reviewers, project_view_states, milestones, tasks, task_assignees, task_dependencies, task_reschedule_logs, task_comments, task_reviews, issues, design_changes, design_change_affected_disciplines, cost_validations |
| Document and Knowledge Management | documents, media_assets, attachments, document_chunks, rag_index_jobs, ingested_files, ingestion_jobs |
| BIM and Engineering Coordination | ifc_model_groups, ifc_model_versions, ifc_spatial_nodes, ifc_elements, ifc_entity_links, ifc_comparisons, ifc_change_records, ifc_impact_suggestions, ifc_coordination_findings, ifc_suggestions, ifc_processing_jobs, ai_insights |
| Field Execution, Collaboration, and AI Records | field_submissions, field_submission_photos, photo_categories, photo_category_assignments, site_reports, site_report_templates, voice_recordings, voice_analyses, voice_action_drafts, voice_clarifications, voice_execution_logs, ai_action_versions, domain_events, ai_provider_calls, domain_event_deliveries, notifications, device_tokens, conversations, conversation_participants, messages, message_recipient_states, owner_requests, reminder_rules, reminder_events, site_visits, site_visit_participants, ai_insight_sources, agent_runs, background_jobs |

The exact per-column schema follows directly from imported metadata and is emitted below in compact tables by a subsequent audit pass. Historical migrations and live database can differ; do not claim live schema equivalence.

## 3. Actual Classes and Services

Project/task models: `Project`, `ProjectMember`, `ProjectConsultantReviewer`, `ProjectViewState` in `models/project.py`; `Task`, `TaskDependency`, `TaskRescheduleLog`, `TaskComment`, `TaskReview`, `task_assignees` in `models/task.py`. Task has project/milestone/creator/reviewer relations, many-to-many assignees and dependency/review/comment/log collections. There is no TaskService class: routes are functions in `api/tasks.py` (`create_task:627`, `update_task:696`, progress `:938`, start `:1005`, submit `:1228`, approve `:1412`, reject `:1469`). Shared function `task_progress_service.update_task_progress`.

Document classes: `Document`, `MediaAsset`; `IngestedFile`, `IngestionJob`; `DocumentChunk`, `RagIndexJob`. Ingestion `ProcessorRegistry` dispatches processor contracts; `pipeline.register_upload/queue/run/dispatch/process_file` are functions. RAG types `ChunkSource`, `PreparedChunk`, `ScoredChunk`; `VectorStore` Protocol and `PgVectorStore`; `EmbeddingService`; `RetrievedChunk` plus `retrieve`; `AnswerService`, `Citation`, `Answer`; `Conflict` and `validate`.

Routing: `KnowledgeSource`, `RoutingDecision`, `SourceAvailability`, `route_question` in `knowledge_router.py`; `VoiceRoute`, `RouteDecision`, `route_request` in `voice_router.py`. AI tools use registry/runtime/read/write functions. Voice classes include `ConstructionVoiceAnalysisService`, `TranscriptionService`, `VoiceContextBuilder`, `VoiceRulesEngine`; command interpretation and draft construction are standalone functions. Records: `VoiceAnalysis`, `VoiceActionDraft`, `VoiceClarification`, `VoiceExecutionLog`.

## 4. Actual Sequence Flows

**SEQ-01 Auth:** `POST /api/v1/auth/login`: rate-limit/revocation cleanup, normalized email lookup, Argon2 verify, inactive/suspended refusal, pending activation, commit, access+refresh JWT. Wrong credentials record hit and 401; threshold gives 429. `/auth/refresh` validates type/expiry/revocation/user, revokes old refresh-token hash and issues new pair; uniqueness race returns 401. Bearer `get_current_user` checks revoked hash, signature/expiry/type/sub UUID/user/status and password-change restrictions. Permission dependency calculates effective permission and returns 403 on denial. References `api/auth.py:50-168`, `core/deps.py:25-106`, `core/security.py`, `services/authorization.py:69-150`.

**SEQ-02 Jobs:** enqueue `BackgroundJob` QUEUED; partial live dedupe. Claim uses advisory xact lock, queue running capacity, due job `FOR UPDATE SKIP LOCKED`, increment attempt and owner/heartbeat, commit. Handler dispatch; heartbeat and owner+attempt fencing. Success SUCCEEDED; permanent policy reject REJECTED; exception/stale worker retries with exponential delay or FAILED at max; stale/max-duration reaper recovers. Worker waits for migration head and drains on shutdown. `services/jobs/queue.py:65-248`, `runner.py`, `handlers.py`, `worker.py`.

**SEQ-03 RAG:** `POST /api/v1/rag/query`; feature gate, project and source access; only READY indexed IDs passed to retrieval; route question when no named document. XLSX can take deterministic workbook-analysis path. Otherwise embed query, pgvector cosine search restricted to project and readable document/file IDs, answer with constrained JSON verbatim claims, validate citations and conflicts, recheck readable chunks. Returns outcome/citations/route. Errors: feature/provider 503, access 403, wrong project 400, unindexed 409, source missing 404. `api/rag.py:258-419`, `services/rag/{retrieval,store,answering,validation}.py`, `insight_access.py`.

**SEQ-04 Voice:** `POST /api/v1/voice/commands` multipart; feature/quota/idempotency/auth checks, bounded audio validation (415), private save, Attachment+VoiceAnalysis creation/audit/commit; analysis/transcription occurs in request call. Reply/clarification/edit/evidence routes precede confirmation. `POST .../{id}/confirm` locks, owner/version checks, ready-state, selected draft/missing fields/high-risk detail checks, sets CONFIRMED/REMOVED. `POST .../execute` locks and checks actor/version; engine revalidates capability, permissions, evidence, confidence and current target, then executes selected drafts individually with audit/log/snapshots and per-action commits. Outcomes EXECUTED/PARTIALLY_EXECUTED; cancellation forbidden while executing/after execution. `api/voice.py:100-205,674-734,880-990`, `voice_rules_engine.py:40-402`.

**SEQ-05 notifications/realtime:** `notify` persists Notification and fans out; transaction after_commit sends queued push, rollback discards. Push reads active device tokens and FCM. SSE ticket endpoint requires bearer; stream endpoint validates short-lived ticket/user, subscribes broker, emits event frames and heartbeats, unsubscribes on disconnect. Cross-API-worker event path via PostgreSQL LISTEN/NOTIFY. Realtime disabled→503/fetch fallback. Push disabled means in-app remains. `notification_service.py:75-168`, `realtime/publisher.py:126-178`, `api/events.py:52-205`, `push/dispatcher.py:44-197`.

## 5. State Machines

**Task:** `TaskStatus` enum is BACKLOG, TODO, IN_PROGRESS, UNDER_REVIEW, REWORK_REQUIRED, BLOCKED, DONE, CANCELLED (`models/enums.py:60-67`); it does not itself encode valid edges. Creation only backlog/todo. Start only TODO, work permission, dependencies done and no open blocker. Progress range 0–100; assignee must be in progress/rework; decrease only rework/rejected. Blocker report→BLOCKED; resume requires blockers resolved/dependencies done. Submit requires in progress/rework, review required, assignee 100%; creates pending TaskReview and UNDER_REVIEW. Reviewer can claim, request clarification (clarification_requested then submitter response resets pending), approve→DONE, reject→REWORK_REQUIRED. Review-disabled execution completion only at 100%→DONE. Separate `Task.review_status` and `TaskReview.status` strings. `api/tasks.py:626-880,1005-1063,1133-1316,1344-1600`; `consultant_approval_policy.py`.

**File:** `IngestedFile.status`: UPLOADED→VALIDATING→CLASSIFIED→QUEUED→PROCESSING→READY/PARTIAL/FAILED. Synchronous QUEUED may settle directly; READY/PARTIAL/FAILED may retry to QUEUED. Invalid edge raises. Independent `index_status`: NOT_INDEXED/INDEXING/READY/FAILED. `IngestionJob` attempt status is another field. Unsupported format may be PARTIAL; image no OCR/drawing no parse. `services/ingestion/state.py:1-75`, `pipeline.py`, `services/rag/ingestion.py:74-228`.

**BackgroundJob:** QUEUED→RUNNING→SUCCEEDED or REJECTED; exception/stale lease goes back QUEUED or FAILED at max attempts; deferred work returns QUEUED and extends ceiling. Do not combine with IFCProcessingJob, IngestionJob, RagIndexJob or DomainEventDelivery state fields. `services/jobs/queue.py:118-248`, `models/background_job.py`.

## 6. Deployment Architecture

Compose services: `db`/container `Construction_db`, pgvector PostgreSQL 15, port 5432; `backend`/`construction_backend`, port 8000; `worker`/`construction_worker`, same image, 60s stop grace; `frontend`/`construction_frontend`, host 5173 and 50073 mapped to 80; optional profile `flutter-tools`. Bridge network `app-network`. Persistent volumes `postgres_data`, `uploads_data`, `voice_audio_data`; read-only secrets bind mount. Frontend waits for backend health; API/worker wait healthy DB. API image startup waits DB, migrates, bootstraps RBAC/admin, optional demo seed, then Uvicorn; worker waits DB/schema and runs jobs, no migrations. No broker service. Optional push/RAG/MCP feature gates as above. References `docker-compose.yml`, backend/frontend Dockerfiles, `frontend/nginx.conf`. Runtime deployment not tested.

## 7. Functional Workflow Verification

- Effective permissions: office-role permission union project-role; global override then project override; admin-locked restored; external permissions capped; project reachability applied. `services/rbac.py:318-361`, `authorization.py:48-150,246-355`, `core/deps.py:129-248`.
- Task execution/review: permissions, assignment validation, dependency gates, progress/blocker, review assignment/evidence snapshot/clarification/approve/rework; emits audit, notification/domain/realtime events. `api/tasks.py`; review policy module.
- Document: document upload and unified project-file ingestion are distinct record paths; ingestion hashes/classifies/processes and optionally RAG indexes; chunks stored in pgvector. Do not assert every Document automatically traverses unified ingestion. `api/documents.py:153-266`, `api/ingestion.py:119-168`, `services/ingestion/pipeline.py`, `services/rag/ingestion.py`.
- IFC: upload project-scoped, duplicate hash guard, durable parse; hierarchy/elements/properties/quality/findings/suggestions; separate geometry job; version comparisons and impact suggestions; human review routes. AI analysis switch off by default. `api/ifc.py`, `services/ifc_processing_service.py:39-50,207-475,478-755`, `ifc_geometry_service.py`.
- Design revision: `DesignChange` and affected disciplines/API exist. IFC comparison impacts are separate; don’t claim an automatic bridge absent a direct code path.
- Site reports: `SiteReport`/templates and API, submission/review/verification; voice draft integration exists. See `api/site_reports.py`, model, `api/voice.py`.
- AI insight: AIInsight/source, engine/agent and review API exist; auto-analysis default false. Distinguish suggestion from human review and confirmed action. See `services/ai_insight_engine.py`, `services/agents`, `api/ai_intelligence.py`, `core/config.py`.

## 8. Diagram Verification Matrix

| No./ID/title | Verified implementation/source | Caveat / not to depict as implemented |
|---|---|---|
| 1 CON-01 Design-to-Execution Integration | Project-scoped tasks/docs/IFC/field/report records | Don’t imply every subsystem auto-syncs |
| 2 CTX-01 System Context | React/Flutter, API, PostgreSQL, optional OpenAI/FCM/SMTP | External runtime unavailable |
| 3 ARC-01 Logical Subsystem Architecture | API→services→models; worker/jobs; scheduler/realtime | No message broker |
| 4 ARC-02 Technical System Architecture | Compose React/Nginx, Flutter client, FastAPI, worker, PostgreSQL; REST/SSE/SQL | Mobile not Compose service; runtime untested |
| 5 UC-01 Authentication and Access Management | JWT login/refresh/revoke, permissions | Public registration disabled |
| 6 UC-02 Project Planning and Stakeholder Management | Projects/members/roles/tasks/milestones/reviews | Legacy role enum removed |
| 7 UC-03 Document Management and Engineering Coordination | Documents, files, RAG, IFC | Drawing extraction/OCR absent |
| 8 UC-04 Field Execution and Collaboration | Field submission/photos, task/issues/reports/messages | Verification configurable |
| 9 UC-05 AI-Assisted Engineering and Voice Interaction | RAG, insights, voice drafts and confirm | Feature gates; no autonomous confirmed action |
| 10 DFD-01 System-Level Data Flow | Client/API/DB/jobs/provider paths above | Use actual data paths only |
| 11 DFD-02 Document Ingestion and Knowledge Retrieval | Upload→private storage→processor→optional chunks/embeddings | Document and unified file paths coexist |
| 12 DFD-03 BIM Processing and Impact Analysis | IFC parse→elements/findings→compare→impact→human review | Geometry/AI separate gates/statuses |
| 13 DFD-04 Field Reporting and AI-Assisted Execution | Field/voice records and user-confirmed actions | Voice analysis synchronous |
| 14 ACT-01 Effective Permission Resolution | Role union/override/cap/access; authorization.py:69-150 | No retired role hardcoding |
| 15 ACT-02 Task Execution and Engineering Review | Task route gates and review sequence | Enum alone is not transition map |
| 16 ACT-03 Document Upload, Processing and Indexing | Document and ingestion APIs/pipeline/RAG | Separate status machines |
| 17 ACT-04 IFC Processing and Coordination | Parse, geometry, comparison, findings, review | IFC AI off default |
| 18 ACT-05 Design Revision and Impact Review | DesignChange API; IFC impacts | Don’t conflate subsystems |
| 19 ACT-06 Site Report Creation and Submission | SiteReport APIs/templates/voice draft | Verify exact route gates in source |
| 20 ACT-07 AI Insight and Human Review | Insight model/source/review routes | Auto-analysis off default |
| 21 SEQ-01 Authentication | `api/auth.py`, `core/deps.py`, `services/authorization.py` | Code path only |
| 22 SEQ-02 Durable Jobs | queue claim/lease/retry/reaper | Other job table states differ |
| 23 SEQ-03 RAG Q&A | `api/rag.py:258-419`, RAG services | Provider/runtime untested |
| 24 SEQ-04 Voice Confirmation | `api/voice.py:100-205,880-990`, VoiceRulesEngine | User confirmation is required |
| 25 SEQ-05 Notification/Realtime | notification, SSE, PG LISTEN/NOTIFY, push | Push disabled default; SSE no durable replay |
| 26 ER-01 Identity/Access | Schema group inventory above | Permission catalogue lives in code |
| 27 ER-02 Project/Management | Projects/tasks/junctions/reviews | Polymorphic refs not FKs |
| 28 ER-03 Document/Knowledge | Docs/files/jobs/chunks/attachments | Live DB inaccessible |
| 29 ER-04 BIM/Coordination | IFC groups/versions/elements/nodes/comparisons/impacts | Geometry artifact not relational table |
| 30 ER-05 Field/Collaboration/AI | Field/photos/reports/voice/events/insights/messages | Polymorphic refs not FKs |
| 31 CLS-01 Core Domain Classes | Actual model classes/routes in section 3 | No invented TaskService |
| 32 CLS-02 Retrieval/Assistant | EmbeddingService, PgVectorStore, AnswerService, routing, VoiceRulesEngine | Router functions are standalone |
| 33 STM-01 Task Lifecycle | Enum + route conditions in section 5 | Separate review status fields |
| 34 STM-02 File Processing | ingestion state and index state in section 5 | IngestionJob separate |
| 35 DEP-01 Compose Deployment | Compose services/ports/volumes in section 6 | Config-only, daemon unavailable |

**Uncertainty register:** current ORM metadata includes 83 tables; actual live DB and Alembic revision could not be queried. Docker daemon unavailable. Source tree has extensive pre-existing modifications/untracked migrations; this reference audits that current state, not commit provenance. No test or manual runtime pass is claimed. Detailed column tables can be regenerated from the included model definitions; inspect model files for exact relationship optionality and DB-specific indexes/checks before final ERD decisions.
