# Domain Event Worker Runbook

## Scope

This runbook covers the Phase 0/1 transactional outbox and durable PostgreSQL
worker. It does not enable the Evidence Case Engine and it does not authorize
automatic engineering decisions.

## Feature flags

| Setting | Default | Purpose |
| --- | --- | --- |
| `DOMAIN_EVENT_WORKER_ENABLED` | `false` | Starts scheduled materialization and delivery of committed events. |
| `DOMAIN_EVENT_WORKER_INTERVAL_SECONDS` | `10` | Worker tick cadence. |
| `DOMAIN_EVENT_WORKER_BATCH_SIZE` | `20` | Maximum events/deliveries claimed per tick. |
| `DOMAIN_EVENT_LEASE_SECONDS` | `300` | Crash-recovery lease. Set above the validated maximum handler duration. |
| `DOMAIN_EVENT_MAX_ATTEMPTS` | `5` | Bounded attempts before dead letter. |
| `DOMAIN_EVENT_BACKOFF_BASE_SECONDS` | `10` | Initial retry delay before deterministic jitter. |
| `DOMAIN_EVENT_BACKOFF_MAX_SECONDS` | `900` | Backoff ceiling. |
| `AGENT_AUTO_ANALYSIS_ENABLED` | `false` | Materializes the optional automatic-agent handler for new events. |

The deterministic handler has no paid provider calls. Keep automatic agents
off during the first rollout.

## Deployment and rollout

1. Back up the database and verify the repository migration graph has one head.
2. Deploy code with both flags false.
3. Run `alembic upgrade head`. The migration is additive: it adds envelope
   fields and `domain_event_deliveries`. Historical event rows are not replayed
   automatically.
4. Verify API health and inspect pending events. No request should wait for a
   handler and no delivery should exist until the worker is enabled.
5. Enable `DOMAIN_EVENT_WORKER_ENABLED=true` on one rollout environment. The
   scheduler advisory lock ensures only one API process dispatches a tick;
   `SKIP LOCKED` and leases remain the correctness boundary.
6. Confirm deterministic receipts complete and observe queue delay, retries,
   dead letters, duration, success/failure and lease recovery.
7. Expand the worker rollout. Keep `AGENT_AUTO_ANALYSIS_ENABLED=false` until
   deterministic processing has remained healthy for the agreed observation
   period.
8. Enable automatic agents separately only after verifying project-manager
   authority, notification volume and handler duration. No global principal is
   used and a project without an active accountable manager is skipped.

## Operational API

The following project-scoped routes require `ai.review_insight`, project access
and an internal account under the existing authorization rules:

- `GET /api/v1/projects/{project_id}/agents/event-queue`
- `GET /api/v1/projects/{project_id}/agents/event-deliveries/dead-letter`
- `POST /api/v1/projects/{project_id}/agents/event-deliveries/{delivery_id}/retry`

Responses expose identifiers, handler identity, counters, timestamps and
redacted error codes only. They never return event payloads, evidence text,
document contents or exception messages.

## Status interpretation

- Event `PENDING`: committed and waiting for materialization.
- Event `READY`/`PROCESSING`: at least one durable receipt exists.
- Delivery `RUNNING`: leased to one worker.
- Delivery `RETRY`: transient failure with a future attempt time.
- Delivery `COMPLETED`: handler effects and receipt committed together.
- Delivery `DEAD_LETTER`: terminal validation failure or bounded retries
  exhausted. Operator review is required.

Processing is at-least-once. Handler effects must remain idempotent even though
the database transaction makes the existing deterministic and agent effects
atomic with receipt completion.

## Rollback

1. Set `AGENT_AUTO_ANALYSIS_ENABLED=false` first.
2. Set `DOMAIN_EVENT_WORKER_ENABLED=false` and restart the application. New
   business operations continue to commit their outbox rows; processing pauses.
3. Deploy the prior application version if needed. Leave the additive schema in
   place so receipts and forensic state are preserved.
4. Re-enable the worker after the corrected deployment. Expired running leases
   are reclaimed automatically.
5. Downgrade the database only as a last-resort maintenance operation after a
   backup and explicit acceptance that delivery receipts will be lost. Never
   downgrade while any worker is enabled.

## Known limitations

- The in-application scheduler is the MVP host; a dedicated worker process is
  the production direction.
- There is no mid-handler lease heartbeat. Keep the lease longer than measured
  worst-case execution time until heartbeat renewal is implemented.
- Events have no global ordering guarantee. Handlers read authoritative current
  state and use entity/project identity rather than assuming sequence.
- Agent cooldown remains per agent/project and may coalesce distinct events;
  it should be replaced by affected-scope coalescing before broader automatic
  analysis rollout.
- The local development database may require migration-history repair if its
  `alembic_version` references a revision no longer present in the repository;
  never stamp it forward without locating the missing migration or restoring a
  known-good backup.
