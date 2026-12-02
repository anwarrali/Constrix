# Constrix ORM Schema and Class Reference

Generated from current SQLAlchemy ORM metadata; ORM schema only, not live PostgreSQL. Runtime DB was inaccessible. PostgreSQL enums retain ORM type names and value list where available. All mapped timestamp/UUID mixin fields are included. Total registered tables: 83.

## ER-01 Identity and Access Control

### `companies`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `name` | `VARCHAR(200)` | NO | UNIQUE |
| `description` | `TEXT` | YES |  |
| `address` | `VARCHAR(500)` | YES |  |
| `phone` | `VARCHAR(30)` | YES |  |
| `email` | `VARCHAR(255)` | YES |  |
| `is_active` | `BOOLEAN` | NO |  |
| `kind` | `VARCHAR(30)` | NO |  |
| `is_tenant` | `BOOLEAN` | NO |  |
| `branding_json` | `JSONB` | NO |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

### `password_reset_tokens`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `user_id` | `UUID` | NO | FK → `users.id` ON DELETE CASCADE |
| `token_hash` | `VARCHAR(128)` | NO | UNIQUE |
| `expires_at` | `DATETIME` | NO |  |
| `used_at` | `DATETIME` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

### `users`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `full_name` | `VARCHAR(150)` | NO |  |
| `email` | `VARCHAR(255)` | NO | UNIQUE |
| `hashed_password` | `VARCHAR(255)` | NO |  |
| `phone_number` | `VARCHAR(30)` | YES |  |
| `avatar_url` | `VARCHAR(500)` | YES |  |
| `status` | `VARCHAR(9)` | NO |  |
| `is_email_verified` | `BOOLEAN` | NO |  |
| `is_superuser` | `BOOLEAN` | NO |  |
| `must_change_password` | `BOOLEAN` | NO |  |
| `invitation_accepted` | `BOOLEAN` | NO |  |
| `organization` | `VARCHAR(200)` | YES |  |
| `company_id` | `UUID` | YES | FK → `companies.id` |
| `org_role_id` | `UUID` | NO | FK → `roles.id` ON DELETE RESTRICT |
| `is_internal` | `BOOLEAN` | NO |  |
| `telegram_chat_id` | `VARCHAR(64)` | YES |  |
| `notify_by_email` | `BOOLEAN` | NO |  |
| `notify_by_telegram` | `BOOLEAN` | NO |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

### `engineer_profiles`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `user_id` | `UUID` | NO | FK → `users.id` ON DELETE CASCADE; UNIQUE |
| `discipline` | `VARCHAR(13)` | NO |  |
| `license_number` | `VARCHAR(100)` | YES |  |
| `years_of_experience` | `INTEGER` | YES |  |
| `employee_id` | `VARCHAR(50)` | YES |  |
| `can_act_as_project_manager` | `BOOLEAN` | NO |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique : `['user_id']`

### `user_permission_overrides`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `user_id` | `UUID` | NO | FK → `users.id` ON DELETE CASCADE |
| `project_id` | `UUID` | YES | FK → `projects.id` ON DELETE CASCADE |
| `permission_code` | `VARCHAR(80)` | NO |  |
| `allowed` | `BOOLEAN` | NO |  |
| `reason` | `TEXT` | YES |  |
| `updated_by_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_user_permission_override: `['user_id', 'permission_code', 'project_id']`

### `consultant_engineer_scopes`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `consultant_user_id` | `UUID` | NO | FK → `users.id` ON DELETE CASCADE |
| `engineer_user_id` | `UUID` | NO | FK → `users.id` ON DELETE CASCADE |
| `assigned_by_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_consultant_engineer_scope: `['project_id', 'consultant_user_id', 'engineer_user_id']`

### `roles`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `organization_id` | `UUID` | YES | FK → `companies.id` ON DELETE CASCADE |
| `code` | `VARCHAR(60)` | NO |  |
| `name_en` | `VARCHAR(120)` | NO |  |
| `name_ar` | `VARCHAR(120)` | YES |  |
| `description` | `TEXT` | YES |  |
| `scope` | `VARCHAR(10)` | NO |  |
| `is_internal_only` | `BOOLEAN` | NO |  |
| `is_system` | `BOOLEAN` | NO |  |
| `undeletable` | `BOOLEAN` | NO |  |
| `rank` | `INTEGER` | NO |  |
| `is_active` | `BOOLEAN` | NO |  |
| `is_archived` | `BOOLEAN` | NO |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- check ck_roles_scope: `scope IN ('ORG','PROJECT','BOTH')`

### `role_permissions`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `role_id` | `UUID` | NO | FK → `roles.id` ON DELETE CASCADE |
| `permission_code` | `VARCHAR(80)` | NO |  |
| `allowed` | `BOOLEAN` | NO |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_role_permission: `['role_id', 'permission_code']`

### `disciplines`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `organization_id` | `UUID` | YES | FK → `companies.id` ON DELETE CASCADE |
| `code` | `VARCHAR(60)` | NO |  |
| `name_en` | `VARCHAR(120)` | NO |  |
| `name_ar` | `VARCHAR(120)` | YES |  |
| `ifc_disciplines` | `JSONB` | NO |  |
| `legacy_code` | `VARCHAR(40)` | YES |  |
| `rank` | `INTEGER` | NO |  |
| `is_active` | `BOOLEAN` | NO |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

### `user_disciplines`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `user_id` | `UUID` | NO | FK → `users.id` ON DELETE CASCADE |
| `discipline_id` | `UUID` | NO | FK → `disciplines.id` ON DELETE CASCADE |
| `is_primary` | `BOOLEAN` | NO |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_user_discipline: `['user_id', 'discipline_id']`

### `organization_memberships`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `user_id` | `UUID` | NO | FK → `users.id` ON DELETE CASCADE |
| `organization_id` | `UUID` | NO | FK → `companies.id` ON DELETE CASCADE |
| `role_id` | `UUID` | YES | FK → `roles.id` ON DELETE RESTRICT |
| `is_active` | `BOOLEAN` | NO |  |
| `is_primary` | `BOOLEAN` | NO |  |
| `job_title` | `VARCHAR(120)` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_organization_membership: `['user_id', 'organization_id']`

### `project_parties`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `kind` | `VARCHAR(30)` | NO |  |
| `display_name` | `VARCHAR(200)` | NO |  |
| `parent_party_id` | `UUID` | YES | FK → `project_parties.id` ON DELETE SET NULL |
| `is_primary` | `BOOLEAN` | NO |  |
| `contact_name` | `VARCHAR(150)` | YES |  |
| `contact_email` | `VARCHAR(255)` | YES |  |
| `contact_phone` | `VARCHAR(30)` | YES |  |
| `notes` | `TEXT` | YES |  |
| `is_active` | `BOOLEAN` | NO |  |
| `created_by_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- check ck_project_party_kind: `kind IN ('CLIENT','MAIN_CONTRACTOR','SUBCONTRACTOR','CONSULTANT','SUPPLIER','AUTHORITY','OTHER')`
- unique uq_project_party_name: `['project_id', 'display_name', 'kind']`

### `project_member_disciplines`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_member_id` | `UUID` | NO | FK → `project_members.id` ON DELETE CASCADE |
| `discipline_id` | `UUID` | NO | FK → `disciplines.id` ON DELETE CASCADE |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_project_member_discipline: `['project_member_id', 'discipline_id']`

### `document_party_shares`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `document_id` | `UUID` | NO | FK → `documents.id` ON DELETE CASCADE |
| `party_id` | `UUID` | NO | FK → `project_parties.id` ON DELETE CASCADE |
| `shared_by_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `note` | `TEXT` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_document_party_share: `['document_id', 'party_id']`

### `audit_logs`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `actor_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `project_id` | `UUID` | YES | FK → `projects.id` ON DELETE SET NULL |
| `entity_type` | `VARCHAR(80)` | NO |  |
| `entity_id` | `UUID` | YES |  |
| `action` | `VARCHAR(80)` | NO |  |
| `details` | `TEXT` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

### `revoked_tokens`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `token_hash` | `VARCHAR(128)` | NO | UNIQUE |
| `expires_at` | `DATETIME` | NO |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

### `rate_limit_hits`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `scope` | `VARCHAR(40)` | NO |  |
| `key` | `VARCHAR(200)` | NO |  |
| `created_at` | `DATETIME` | NO |  |
| `id` | `UUID` | NO | PK |

### `mcp_client_tokens`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `user_id` | `UUID` | NO | FK → `users.id` ON DELETE CASCADE |
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `name` | `VARCHAR(120)` | NO |  |
| `token_hash` | `VARCHAR(64)` | NO |  |
| `prefix` | `VARCHAR(24)` | NO |  |
| `scopes` | `VARCHAR(200)` | NO |  |
| `expires_at` | `DATETIME` | NO |  |
| `last_used_at` | `DATETIME` | YES |  |
| `revoked_at` | `DATETIME` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

### `otp_challenges`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `user_id` | `UUID` | NO | FK → `users.id` ON DELETE CASCADE |
| `purpose` | `VARCHAR(60)` | NO |  |
| `code_hash` | `VARCHAR(128)` | NO |  |
| `expires_at` | `DATETIME` | NO |  |
| `attempts` | `INTEGER` | NO |  |
| `max_attempts` | `INTEGER` | NO |  |
| `consumed_at` | `DATETIME` | YES |  |
| `invalidated_at` | `DATETIME` | YES |  |
| `invalidated_reason` | `VARCHAR(40)` | YES |  |
| `delivery_channel` | `VARCHAR(20)` | NO |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

### `step_up_grants`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `user_id` | `UUID` | NO | FK → `users.id` ON DELETE CASCADE |
| `purpose` | `VARCHAR(60)` | NO |  |
| `challenge_id` | `UUID` | YES | FK → `otp_challenges.id` ON DELETE SET NULL |
| `expires_at` | `DATETIME` | NO |  |
| `consumed_at` | `DATETIME` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

## ER-02 Project Planning and Management

### `projects`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `name` | `VARCHAR(200)` | NO |  |
| `description` | `TEXT` | YES |  |
| `location` | `VARCHAR(255)` | YES |  |
| `project_type` | `VARCHAR(100)` | YES |  |
| `status` | `VARCHAR(9)` | NO |  |
| `start_date` | `DATE` | YES |  |
| `planned_end_date` | `DATE` | YES |  |
| `actual_end_date` | `DATE` | YES |  |
| `budget_total` | `NUMERIC(14, 2)` | YES |  |
| `budget_spent` | `NUMERIC(14, 2)` | YES |  |
| `completion_percentage` | `NUMERIC(5, 2)` | NO |  |
| `company_id` | `UUID` | YES | FK → `companies.id` ON DELETE SET NULL |
| `owner_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `project_manager_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `consultant_approval_mode` | `VARCHAR(23)` | NO |  |
| `field_evidence_verification_required` | `BOOLEAN` | NO |  |
| `cover_image_url` | `VARCHAR(500)` | YES |  |
| `task_code_counter` | `INTEGER` | NO |  |
| `milestone_code_counter` | `INTEGER` | NO |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

### `project_members`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `user_id` | `UUID` | NO | FK → `users.id` ON DELETE CASCADE |
| `project_role_id` | `UUID` | YES | FK → `roles.id` ON DELETE RESTRICT |
| `party_id` | `UUID` | YES | FK → `project_parties.id` ON DELETE SET NULL |
| `is_active` | `BOOLEAN` | NO |  |
| `assignment_title` | `VARCHAR(120)` | YES |  |
| `project_discipline` | `VARCHAR(30)` | YES |  |
| `project_notes` | `TEXT` | YES |  |
| `is_site_engineer` | `BOOLEAN` | NO |  |
| `assigned_by_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_project_member: `['project_id', 'user_id']`

### `project_consultant_reviewers`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `user_id` | `UUID` | NO | FK → `users.id` ON DELETE CASCADE |
| `discipline` | `VARCHAR(50)` | YES |  |
| `assigned_by_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_project_consultant_reviewer_assignment: `['project_id', 'user_id', 'discipline']`

### `project_view_states`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `user_id` | `UUID` | NO | FK → `users.id` ON DELETE CASCADE |
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `last_viewed_at` | `DATETIME` | NO |  |
| `previous_viewed_at` | `DATETIME` | YES |  |
| `view_count` | `INTEGER` | NO |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_project_view_state_user_project: `['user_id', 'project_id']`

### `milestones`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `milestone_code` | `VARCHAR(30)` | NO |  |
| `name` | `VARCHAR(250)` | NO |  |
| `description` | `TEXT` | YES |  |
| `planned_date` | `DATE` | NO |  |
| `actual_date` | `DATE` | YES |  |
| `created_by_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_milestones_project_code: `['project_id', 'milestone_code']`

### `task_assignees`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `task_id` | `UUID` | NO | PK; FK → `tasks.id` ON DELETE CASCADE |
| `user_id` | `UUID` | NO | PK; FK → `users.id` ON DELETE CASCADE |
| `assigned_at` | `DATETIME` | NO |  |

**Constraints:**
- composite_primary_key : `['task_id', 'user_id']`
- unique uq_task_assignee_pair: `['task_id', 'user_id']`

### `tasks`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `milestone_id` | `UUID` | YES | FK → `milestones.id` ON DELETE SET NULL |
| `name` | `VARCHAR(250)` | NO |  |
| `task_code` | `VARCHAR(30)` | NO |  |
| `description` | `TEXT` | YES |  |
| `sort_order` | `INTEGER` | NO |  |
| `discipline` | `VARCHAR(50)` | YES |  |
| `status` | `VARCHAR(15)` | NO |  |
| `priority` | `VARCHAR(8)` | NO |  |
| `created_by_id` | `UUID` | NO | FK → `users.id` ON DELETE RESTRICT |
| `planned_start_date` | `DATE` | YES |  |
| `planned_end_date` | `DATE` | YES |  |
| `actual_start_date` | `DATE` | YES |  |
| `actual_end_date` | `DATE` | YES |  |
| `duration_days` | `INTEGER` | YES |  |
| `progress_percentage` | `NUMERIC(5, 2)` | NO |  |
| `review_required` | `BOOLEAN` | NO |  |
| `review_due_date` | `DATE` | YES |  |
| `voice_evidence_requirements` | `JSONB` | NO |  |
| `submitted_for_review_at` | `DATE` | YES |  |
| `reviewed_at` | `DATE` | YES |  |
| `reviewed_by_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `consultant_comments` | `TEXT` | YES |  |
| `rejection_reason` | `TEXT` | YES |  |
| `review_status` | `VARCHAR(30)` | YES |  |
| `is_critical_path` | `BOOLEAN` | NO |  |
| `is_milestone` | `BOOLEAN` | NO |  |
| `total_float_days` | `INTEGER` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- check ck_tasks_duration_days_positive: `duration_days IS NULL OR duration_days >= 1`
- unique uq_tasks_project_task_code: `['project_id', 'task_code']`

### `task_dependencies`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `task_id` | `UUID` | NO | FK → `tasks.id` ON DELETE CASCADE |
| `depends_on_task_id` | `UUID` | NO | FK → `tasks.id` ON DELETE CASCADE |
| `dependency_type` | `VARCHAR(16)` | NO |  |
| `lag_days` | `INTEGER` | NO |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_task_dependency_pair: `['task_id', 'depends_on_task_id']`
- check ck_task_dependency_not_self: `task_id != depends_on_task_id`

### `task_reschedule_logs`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `task_id` | `UUID` | NO | FK → `tasks.id` ON DELETE CASCADE |
| `triggered_by_task_id` | `UUID` | YES | FK → `tasks.id` ON DELETE SET NULL |
| `triggered_by_user_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `reason` | `VARCHAR(16)` | NO |  |
| `notes` | `TEXT` | YES |  |
| `previous_start_date` | `DATE` | YES |  |
| `previous_end_date` | `DATE` | YES |  |
| `new_start_date` | `DATE` | YES |  |
| `new_end_date` | `DATE` | YES |  |
| `shift_days` | `INTEGER` | NO |  |
| `is_automatic` | `BOOLEAN` | NO |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

### `task_comments`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `task_id` | `UUID` | NO | FK → `tasks.id` ON DELETE CASCADE |
| `author_id` | `UUID` | NO | FK → `users.id` ON DELETE RESTRICT |
| `content` | `TEXT` | NO |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

### `task_reviews`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `task_id` | `UUID` | NO | FK → `tasks.id` ON DELETE CASCADE |
| `submitted_by_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `reviewed_by_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `submission_number` | `INTEGER` | NO |  |
| `submitted_at` | `DATETIME` | YES |  |
| `reviewed_at` | `DATETIME` | YES |  |
| `status` | `VARCHAR(30)` | NO |  |
| `comments` | `TEXT` | YES |  |
| `rejection_reason` | `TEXT` | YES |  |
| `required_corrections` | `TEXT` | YES |  |
| `completion_note` | `TEXT` | YES |  |
| `clarification_question` | `TEXT` | YES |  |
| `clarification_response` | `TEXT` | YES |  |
| `clarification_requested_at` | `DATETIME` | YES |  |
| `clarification_responded_at` | `DATETIME` | YES |  |
| `evidence_snapshot` | `TEXT` | YES |  |
| `resubmission_of_id` | `UUID` | YES | FK → `task_reviews.id` ON DELETE SET NULL |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

### `cost_validations`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `requested_by_id` | `UUID` | NO | FK → `users.id` ON DELETE RESTRICT |
| `material_name` | `VARCHAR(200)` | NO |  |
| `quantity` | `NUMERIC(12, 2)` | NO |  |
| `unit` | `VARCHAR(30)` | YES |  |
| `location` | `VARCHAR(255)` | YES |  |
| `requested_cost` | `NUMERIC(14, 2)` | NO |  |
| `certified_amount` | `NUMERIC(14, 2)` | YES |  |
| `planned_amount` | `NUMERIC(14, 2)` | YES |  |
| `previously_paid` | `NUMERIC(14, 2)` | NO |  |
| `cost_variance_percentage` | `NUMERIC(8, 2)` | YES |  |
| `market_price_min` | `NUMERIC(14, 2)` | YES |  |
| `market_price_max` | `NUMERIC(14, 2)` | YES |  |
| `risk_level` | `VARCHAR(8)` | YES |  |
| `ai_suggestion` | `TEXT` | YES |  |
| `status` | `VARCHAR(12)` | NO |  |
| `reviewed_by_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `review_notes` | `TEXT` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

### `design_changes`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `task_id` | `UUID` | YES | FK → `tasks.id` ON DELETE SET NULL |
| `owner_request_id` | `UUID` | YES | FK → `owner_requests.id` ON DELETE SET NULL; UNIQUE |
| `title` | `VARCHAR(250)` | NO |  |
| `description` | `TEXT` | YES |  |
| `reason` | `TEXT` | YES |  |
| `related_drawings` | `TEXT` | YES |  |
| `expected_cost_impact` | `NUMERIC(14, 2)` | YES |  |
| `expected_schedule_impact_days` | `INTEGER` | YES |  |
| `review_notes` | `TEXT` | YES |  |
| `source_discipline` | `VARCHAR(50)` | NO |  |
| `proposed_by_id` | `UUID` | NO | FK → `users.id` ON DELETE RESTRICT |
| `approved_by_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `status` | `VARCHAR(12)` | NO |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique : `['owner_request_id']`

### `design_change_affected_disciplines`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `design_change_id` | `UUID` | NO | FK → `design_changes.id` ON DELETE CASCADE |
| `discipline` | `VARCHAR(50)` | NO |  |
| `acknowledged_by_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `acknowledged` | `BOOLEAN` | NO |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

### `issues`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `task_id` | `UUID` | YES | FK → `tasks.id` ON DELETE SET NULL |
| `title` | `VARCHAR(250)` | NO |  |
| `description` | `TEXT` | YES |  |
| `category` | `VARCHAR(80)` | YES |  |
| `due_date` | `DATE` | YES |  |
| `affects_schedule` | `BOOLEAN` | NO |  |
| `resolved_at` | `DATETIME` | YES |  |
| `severity` | `VARCHAR(8)` | NO |  |
| `status` | `VARCHAR(11)` | NO |  |
| `raised_by_id` | `UUID` | NO | FK → `users.id` ON DELETE RESTRICT |
| `assigned_to_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `resolution_notes` | `TEXT` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

## ER-03 Document and Knowledge Management

### `documents`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `task_id` | `UUID` | YES | FK → `tasks.id` ON DELETE SET NULL |
| `uploaded_by_id` | `UUID` | NO | FK → `users.id` ON DELETE RESTRICT |
| `title` | `VARCHAR(250)` | NO |  |
| `document_type` | `VARCHAR(13)` | NO |  |
| `storage_key` | `VARCHAR(500)` | YES |  |
| `file_url` | `VARCHAR(500)` | NO |  |
| `file_size_bytes` | `BIGINT` | YES |  |
| `mime_type` | `VARCHAR(100)` | YES |  |
| `version` | `INTEGER` | NO |  |
| `notes` | `TEXT` | YES |  |
| `index_status` | `VARCHAR(20)` | NO |  |
| `indexed_at` | `DATETIME` | YES |  |
| `index_started_at` | `DATETIME` | YES |  |
| `index_error` | `VARCHAR(500)` | YES |  |
| `page_count` | `INTEGER` | YES |  |
| `detected_format` | `VARCHAR(40)` | YES |  |
| `suggested_document_type` | `VARCHAR(40)` | YES |  |
| `classification_json` | `JSONB` | NO |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

### `media_assets`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `task_id` | `UUID` | YES | FK → `tasks.id` ON DELETE SET NULL |
| `site_report_id` | `UUID` | YES | FK → `site_reports.id` ON DELETE CASCADE |
| `uploaded_by_id` | `UUID` | NO | FK → `users.id` ON DELETE RESTRICT |
| `media_type` | `VARCHAR(8)` | NO |  |
| `file_url` | `VARCHAR(500)` | NO |  |
| `thumbnail_url` | `VARCHAR(500)` | YES |  |
| `caption` | `VARCHAR(500)` | YES |  |
| `project_stage` | `VARCHAR(100)` | YES |  |
| `file_size_bytes` | `BIGINT` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

### `document_chunks`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `document_id` | `UUID` | YES | FK → `documents.id` ON DELETE CASCADE |
| `ingested_file_id` | `UUID` | YES | FK → `ingested_files.id` ON DELETE CASCADE |
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `page_number` | `INTEGER` | NO |  |
| `chunk_index` | `INTEGER` | NO |  |
| `content` | `TEXT` | NO |  |
| `token_count` | `INTEGER` | NO |  |
| `embedding` | `VECTOR(1536)` | NO |  |
| `embedding_model` | `VARCHAR(100)` | NO |  |
| `embedding_dim` | `INTEGER` | NO |  |
| `created_at` | `DATETIME` | NO |  |
| `id` | `UUID` | NO | PK |

**Constraints:**
- check ck_document_chunks_exactly_one_source: `num_nonnulls(document_id, ingested_file_id) = 1`

### `rag_index_jobs`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `requested_by_id` | `UUID` | NO | FK → `users.id` ON DELETE RESTRICT |
| `scope` | `VARCHAR(20)` | NO |  |
| `status` | `VARCHAR(20)` | NO |  |
| `attempt` | `INTEGER` | NO |  |
| `total_sources` | `INTEGER` | NO |  |
| `processed_sources` | `INTEGER` | NO |  |
| `succeeded_sources` | `INTEGER` | NO |  |
| `failed_sources` | `INTEGER` | NO |  |
| `skipped_sources` | `INTEGER` | NO |  |
| `chunk_count` | `INTEGER` | NO |  |
| `embedding_model` | `VARCHAR(100)` | YES |  |
| `started_at` | `DATETIME` | YES |  |
| `completed_at` | `DATETIME` | YES |  |
| `duration_ms` | `INTEGER` | YES |  |
| `failure_code` | `VARCHAR(60)` | YES |  |
| `failure_message` | `TEXT` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

### `attachments`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `original_filename` | `VARCHAR(255)` | NO |  |
| `storage_key` | `VARCHAR(500)` | NO | UNIQUE |
| `file_url` | `VARCHAR(500)` | NO |  |
| `mime_type` | `VARCHAR(150)` | NO |  |
| `file_size_bytes` | `BIGINT` | NO |  |
| `uploaded_by_id` | `UUID` | NO | FK → `users.id` ON DELETE RESTRICT |
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `entity_type` | `VARCHAR(50)` | NO |  |
| `entity_id` | `UUID` | NO |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique : `['storage_key']`

### `ingested_files`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `uploaded_by_id` | `UUID` | NO | FK → `users.id` ON DELETE RESTRICT |
| `parent_file_id` | `UUID` | YES | FK → `ingested_files.id` ON DELETE SET NULL |
| `original_filename` | `VARCHAR(255)` | NO |  |
| `normalized_filename` | `VARCHAR(255)` | NO |  |
| `content_type` | `VARCHAR(150)` | YES |  |
| `detected_format` | `VARCHAR(40)` | YES |  |
| `file_category` | `VARCHAR(30)` | NO |  |
| `document_kind` | `VARCHAR(40)` | YES |  |
| `classification_json` | `JSONB` | NO |  |
| `file_size_bytes` | `BIGINT` | NO |  |
| `storage_key` | `VARCHAR(500)` | NO | UNIQUE |
| `checksum_sha256` | `VARCHAR(64)` | YES |  |
| `duplicate_of_id` | `UUID` | YES | FK → `ingested_files.id` ON DELETE SET NULL |
| `status` | `VARCHAR(20)` | NO |  |
| `progress` | `INTEGER` | NO |  |
| `processor_name` | `VARCHAR(60)` | YES |  |
| `error_code` | `VARCHAR(60)` | YES |  |
| `error_message` | `TEXT` | YES |  |
| `metadata_json` | `JSONB` | NO |  |
| `source_entity_type` | `VARCHAR(40)` | YES |  |
| `source_entity_id` | `UUID` | YES |  |
| `index_status` | `VARCHAR(20)` | NO |  |
| `indexed_at` | `DATETIME` | YES |  |
| `index_started_at` | `DATETIME` | YES |  |
| `index_error` | `VARCHAR(500)` | YES |  |
| `processing_started_at` | `DATETIME` | YES |  |
| `processing_completed_at` | `DATETIME` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique : `['storage_key']`

### `ingestion_jobs`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `file_id` | `UUID` | NO | FK → `ingested_files.id` ON DELETE CASCADE |
| `job_type` | `VARCHAR(40)` | NO |  |
| `idempotency_key` | `VARCHAR(100)` | NO |  |
| `status` | `VARCHAR(30)` | NO |  |
| `attempt` | `INTEGER` | NO |  |
| `started_at` | `DATETIME` | YES |  |
| `completed_at` | `DATETIME` | YES |  |
| `duration_ms` | `INTEGER` | YES |  |
| `failure_code` | `VARCHAR(60)` | YES |  |
| `failure_message` | `TEXT` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_ingestion_job_idempotency: `['file_id', 'job_type', 'idempotency_key']`

## ER-04 BIM and Engineering Coordination

### `ifc_model_groups`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `name` | `VARCHAR(200)` | NO |  |
| `discipline` | `VARCHAR(50)` | YES |  |
| `description` | `TEXT` | YES |  |
| `active_version_id` | `UUID` | YES |  |
| `baseline_version_id` | `UUID` | YES |  |
| `created_by_id` | `UUID` | NO | FK → `users.id` ON DELETE RESTRICT |
| `archived_at` | `DATETIME` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_ifc_group_project_name: `['project_id', 'name']`

### `ifc_model_versions`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `model_group_id` | `UUID` | NO | FK → `ifc_model_groups.id` ON DELETE CASCADE |
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `version_number` | `INTEGER` | NO |  |
| `revision_code` | `VARCHAR(80)` | YES |  |
| `version_type` | `VARCHAR(50)` | NO |  |
| `title` | `VARCHAR(250)` | NO |  |
| `description` | `TEXT` | YES |  |
| `discipline` | `VARCHAR(50)` | YES |  |
| `authoring_source` | `VARCHAR(120)` | YES |  |
| `original_filename` | `VARCHAR(255)` | NO |  |
| `storage_key` | `VARCHAR(500)` | NO | UNIQUE |
| `file_hash` | `VARCHAR(64)` | NO |  |
| `file_size` | `INTEGER` | NO |  |
| `ifc_schema` | `VARCHAR(40)` | YES |  |
| `authoring_application` | `VARCHAR(250)` | YES |  |
| `source_created_at` | `DATETIME` | YES |  |
| `uploaded_by_id` | `UUID` | NO | FK → `users.id` ON DELETE RESTRICT |
| `issue_date` | `DATE` | YES |  |
| `is_active` | `BOOLEAN` | NO |  |
| `is_baseline` | `BOOLEAN` | NO |  |
| `parent_version_id` | `UUID` | YES | FK → `ifc_model_versions.id` ON DELETE SET NULL |
| `processing_status` | `VARCHAR(40)` | NO |  |
| `processing_progress` | `INTEGER` | NO |  |
| `parsing_error_code` | `VARCHAR(80)` | YES |  |
| `parsing_error_message` | `TEXT` | YES |  |
| `support_log_id` | `VARCHAR(40)` | YES |  |
| `entity_count` | `INTEGER` | NO |  |
| `geometry_status` | `VARCHAR(40)` | NO |  |
| `geometry_storage_key` | `VARCHAR(500)` | YES |  |
| `geometry_error` | `TEXT` | YES |  |
| `geometry_stats_json` | `JSONB` | NO |  |
| `geometry_generated_at` | `DATETIME` | YES |  |
| `analysis_status` | `VARCHAR(40)` | NO |  |
| `processing_duration_ms` | `INTEGER` | YES |  |
| `model_summary_json` | `JSONB` | NO |  |
| `asset_type_suggestion` | `VARCHAR(80)` | YES |  |
| `asset_type_confidence` | `FLOAT` | YES |  |
| `asset_type_confirmed` | `VARCHAR(80)` | YES |  |
| `row_version` | `INTEGER` | NO |  |
| `archived_at` | `DATETIME` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_ifc_group_version_number: `['model_group_id', 'version_number']`
- unique uq_ifc_project_file_hash: `['project_id', 'file_hash']`
- unique : `['storage_key']`

### `ifc_spatial_nodes`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `version_id` | `UUID` | NO | FK → `ifc_model_versions.id` ON DELETE CASCADE |
| `global_id` | `VARCHAR(64)` | NO |  |
| `entity_type` | `VARCHAR(80)` | NO |  |
| `name` | `VARCHAR(300)` | NO |  |
| `description` | `TEXT` | YES |  |
| `parent_id` | `UUID` | YES | FK → `ifc_spatial_nodes.id` ON DELETE SET NULL |
| `node_type` | `VARCHAR(40)` | NO |  |
| `elevation` | `FLOAT` | YES |  |
| `area` | `FLOAT` | YES |  |
| `volume` | `FLOAT` | YES |  |
| `metadata_json` | `JSONB` | NO |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_ifc_spatial_version_global_id: `['version_id', 'global_id']`

### `ifc_elements`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `version_id` | `UUID` | NO | FK → `ifc_model_versions.id` ON DELETE CASCADE |
| `global_id` | `VARCHAR(64)` | NO |  |
| `entity_type` | `VARCHAR(80)` | NO |  |
| `name` | `VARCHAR(300)` | NO |  |
| `description` | `TEXT` | YES |  |
| `object_type` | `VARCHAR(200)` | YES |  |
| `predefined_type` | `VARCHAR(100)` | YES |  |
| `tag` | `VARCHAR(120)` | YES |  |
| `storey_node_id` | `UUID` | YES | FK → `ifc_spatial_nodes.id` ON DELETE SET NULL |
| `space_node_id` | `UUID` | YES | FK → `ifc_spatial_nodes.id` ON DELETE SET NULL |
| `zone_node_id` | `UUID` | YES | FK → `ifc_spatial_nodes.id` ON DELETE SET NULL |
| `building_node_id` | `UUID` | YES | FK → `ifc_spatial_nodes.id` ON DELETE SET NULL |
| `discipline` | `VARCHAR(50)` | YES |  |
| `system_name` | `VARCHAR(250)` | YES |  |
| `type_name` | `VARCHAR(250)` | YES |  |
| `material_summary` | `TEXT` | YES |  |
| `properties_json` | `JSONB` | NO |  |
| `quantities_json` | `JSONB` | NO |  |
| `bounding_box_json` | `JSONB` | YES |  |
| `geometry_reference` | `VARCHAR(500)` | YES |  |
| `geometry_hash` | `VARCHAR(64)` | YES |  |
| `placement_hash` | `VARCHAR(64)` | YES |  |
| `metadata_json` | `JSONB` | NO |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_ifc_element_version_global_id: `['version_id', 'global_id']`

### `ifc_entity_links`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `version_id` | `UUID` | NO | FK → `ifc_model_versions.id` ON DELETE CASCADE |
| `ifc_element_id` | `UUID` | YES | FK → `ifc_elements.id` ON DELETE CASCADE |
| `spatial_node_id` | `UUID` | YES | FK → `ifc_spatial_nodes.id` ON DELETE CASCADE |
| `linked_entity_type` | `VARCHAR(40)` | NO |  |
| `linked_entity_id` | `UUID` | NO |  |
| `link_type` | `VARCHAR(60)` | NO |  |
| `confidence` | `FLOAT` | NO |  |
| `source` | `VARCHAR(30)` | NO |  |
| `confirmed_by_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `confirmed_at` | `DATETIME` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_ifc_entity_link: `['version_id', 'ifc_element_id', 'spatial_node_id', 'linked_entity_type', 'linked_entity_id', 'link_type']`

### `ifc_comparisons`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `base_version_id` | `UUID` | NO | FK → `ifc_model_versions.id` ON DELETE CASCADE |
| `target_version_id` | `UUID` | NO | FK → `ifc_model_versions.id` ON DELETE CASCADE |
| `status` | `VARCHAR(40)` | NO |  |
| `summary_json` | `JSONB` | NO |  |
| `started_at` | `DATETIME` | YES |  |
| `completed_at` | `DATETIME` | YES |  |
| `created_by_id` | `UUID` | NO | FK → `users.id` ON DELETE RESTRICT |
| `error` | `TEXT` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_ifc_comparison_pair: `['base_version_id', 'target_version_id']`

### `ifc_change_records`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `comparison_id` | `UUID` | NO | FK → `ifc_comparisons.id` ON DELETE CASCADE |
| `base_element_id` | `UUID` | YES | FK → `ifc_elements.id` ON DELETE SET NULL |
| `target_element_id` | `UUID` | YES | FK → `ifc_elements.id` ON DELETE SET NULL |
| `change_type` | `VARCHAR(40)` | NO |  |
| `match_method` | `VARCHAR(40)` | NO |  |
| `match_confidence` | `FLOAT` | NO |  |
| `property_changes_json` | `JSONB` | NO |  |
| `geometry_change_json` | `JSONB` | NO |  |
| `location_change_json` | `JSONB` | NO |  |
| `severity` | `VARCHAR(20)` | NO |  |
| `discipline` | `VARCHAR(50)` | YES |  |
| `storey` | `VARCHAR(250)` | YES |  |
| `space` | `VARCHAR(250)` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

### `ifc_impact_suggestions`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `comparison_id` | `UUID` | NO | FK → `ifc_comparisons.id` ON DELETE CASCADE |
| `change_record_id` | `UUID` | YES | FK → `ifc_change_records.id` ON DELETE CASCADE |
| `impact_type` | `VARCHAR(50)` | NO |  |
| `affected_entity_type` | `VARCHAR(40)` | NO |  |
| `affected_entity_id` | `UUID` | NO |  |
| `severity` | `VARCHAR(20)` | NO |  |
| `confidence` | `FLOAT` | NO |  |
| `explanation` | `TEXT` | NO |  |
| `evidence_json` | `JSONB` | NO |  |
| `recommended_action` | `TEXT` | NO |  |
| `status` | `VARCHAR(30)` | NO |  |
| `reviewed_by_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `reviewed_at` | `DATETIME` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

### `ifc_coordination_findings`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `version_id` | `UUID` | NO | FK → `ifc_model_versions.id` ON DELETE CASCADE |
| `comparison_id` | `UUID` | YES | FK → `ifc_comparisons.id` ON DELETE SET NULL |
| `element_a_id` | `UUID` | NO | FK → `ifc_elements.id` ON DELETE CASCADE |
| `element_b_id` | `UUID` | YES | FK → `ifc_elements.id` ON DELETE CASCADE |
| `finding_type` | `VARCHAR(50)` | NO |  |
| `severity` | `VARCHAR(20)` | NO |  |
| `confidence` | `FLOAT` | NO |  |
| `storey` | `VARCHAR(250)` | YES |  |
| `space` | `VARCHAR(250)` | YES |  |
| `title` | `VARCHAR(300)` | NO |  |
| `description` | `TEXT` | NO |  |
| `geometry_evidence_json` | `JSONB` | NO |  |
| `affected_disciplines_json` | `JSONB` | NO |  |
| `affected_tasks_json` | `JSONB` | NO |  |
| `suggested_recipients_json` | `JSONB` | NO |  |
| `status` | `VARCHAR(30)` | NO |  |
| `false_positive` | `BOOLEAN` | NO |  |
| `reviewed_by_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `reviewed_at` | `DATETIME` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

### `ifc_suggestions`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `version_id` | `UUID` | NO | FK → `ifc_model_versions.id` ON DELETE CASCADE |
| `suggestion_type` | `VARCHAR(50)` | NO |  |
| `payload_json` | `JSONB` | NO |  |
| `confidence` | `FLOAT` | NO |  |
| `reasoning` | `TEXT` | NO |  |
| `status` | `VARCHAR(30)` | NO |  |
| `reviewed_by_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `reviewed_at` | `DATETIME` | YES |  |
| `applied_entity_type` | `VARCHAR(40)` | YES |  |
| `applied_entity_id` | `UUID` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

### `ai_insights`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `model_revision_id` | `UUID` | YES | FK → `ifc_model_versions.id` ON DELETE CASCADE |
| `fingerprint` | `VARCHAR(64)` | NO |  |
| `insight_type` | `VARCHAR(80)` | NO |  |
| `category` | `VARCHAR(50)` | NO |  |
| `severity` | `VARCHAR(20)` | NO |  |
| `confidence` | `FLOAT` | NO |  |
| `title` | `VARCHAR(300)` | NO |  |
| `description` | `TEXT` | NO |  |
| `reason` | `TEXT` | NO |  |
| `recommended_action` | `TEXT` | NO |  |
| `potential_impact` | `TEXT` | YES |  |
| `message_key` | `VARCHAR(80)` | YES |  |
| `message_params_json` | `JSONB` | NO |  |
| `evidence_json` | `JSONB` | NO |  |
| `affected_json` | `JSONB` | NO |  |
| `related_task_ids_json` | `JSONB` | NO |  |
| `related_issue_ids_json` | `JSONB` | NO |  |
| `related_evidence_ids_json` | `JSONB` | NO |  |
| `source_engine` | `VARCHAR(80)` | NO |  |
| `status` | `VARCHAR(30)` | NO |  |
| `review_note` | `TEXT` | YES |  |
| `reviewed_by_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `reviewed_at` | `DATETIME` | YES |  |
| `resolved_at` | `DATETIME` | YES |  |
| `applied_entity_type` | `VARCHAR(40)` | YES |  |
| `applied_entity_id` | `UUID` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_ai_insight_fingerprint: `['fingerprint']`

### `ifc_processing_jobs`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `version_id` | `UUID` | NO | FK → `ifc_model_versions.id` ON DELETE CASCADE |
| `job_type` | `VARCHAR(40)` | NO |  |
| `idempotency_key` | `VARCHAR(100)` | NO |  |
| `status` | `VARCHAR(30)` | NO |  |
| `progress` | `INTEGER` | NO |  |
| `started_at` | `DATETIME` | YES |  |
| `completed_at` | `DATETIME` | YES |  |
| `duration_ms` | `INTEGER` | YES |  |
| `failure_code` | `VARCHAR(80)` | YES |  |
| `failure_message` | `TEXT` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_ifc_job_idempotency: `['version_id', 'job_type', 'idempotency_key']`

## ER-05 Field Execution, Collaboration and AI Records

### `background_jobs`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `queue` | `VARCHAR(60)` | NO |  |
| `kind` | `VARCHAR(80)` | NO |  |
| `payload` | `JSONB` | NO |  |
| `status` | `VARCHAR(20)` | NO |  |
| `dedupe_key` | `VARCHAR(200)` | YES |  |
| `project_id` | `UUID` | YES | FK → `projects.id` ON DELETE SET NULL |
| `attempts` | `INTEGER` | NO |  |
| `max_attempts` | `INTEGER` | NO |  |
| `run_after` | `DATETIME` | NO |  |
| `locked_by` | `VARCHAR(120)` | YES |  |
| `started_at` | `DATETIME` | YES |  |
| `heartbeat_at` | `DATETIME` | YES |  |
| `finished_at` | `DATETIME` | YES |  |
| `last_error` | `TEXT` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

### `conversations`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `type` | `VARCHAR(15)` | NO |  |
| `title` | `VARCHAR(200)` | YES |  |
| `created_by_id` | `UUID` | NO | FK → `users.id` ON DELETE RESTRICT |
| `context_type` | `VARCHAR(40)` | YES |  |
| `context_id` | `UUID` | YES |  |
| `recipient_group` | `VARCHAR(80)` | YES |  |
| `last_activity_at` | `DATETIME` | NO |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

### `conversation_participants`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `conversation_id` | `UUID` | NO | FK → `conversations.id` ON DELETE CASCADE |
| `user_id` | `UUID` | NO | FK → `users.id` ON DELETE CASCADE |
| `joined_at` | `DATETIME` | NO |  |
| `last_read_message_id` | `UUID` | YES | FK → `messages.id` ON DELETE SET NULL |
| `last_read_at` | `DATETIME` | YES |  |
| `id` | `UUID` | NO | PK |

**Constraints:**
- unique uq_conversation_participant: `['conversation_id', 'user_id']`

### `messages`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `conversation_id` | `UUID` | NO | FK → `conversations.id` ON DELETE CASCADE |
| `sender_id` | `UUID` | NO | FK → `users.id` ON DELETE RESTRICT |
| `content` | `TEXT` | NO |  |
| `priority` | `VARCHAR(20)` | NO |  |
| `requires_acknowledgement` | `BOOLEAN` | NO |  |
| `requires_response` | `BOOLEAN` | NO |  |
| `response_due_at` | `DATETIME` | YES |  |
| `responded_to_message_id` | `UUID` | YES | FK → `messages.id` ON DELETE SET NULL |
| `edited_at` | `DATETIME` | YES |  |
| `deleted_at` | `DATETIME` | YES |  |
| `forwarded_from_message_id` | `UUID` | YES | FK → `messages.id` ON DELETE SET NULL |
| `forward_origin_message_id` | `UUID` | YES | FK → `messages.id` ON DELETE SET NULL |
| `shared_entity_type` | `VARCHAR(40)` | YES |  |
| `shared_entity_id` | `UUID` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- check ck_messages_content_not_blank: `length(btrim(content)) > 0`

### `field_submissions`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `task_id` | `UUID` | NO | FK → `tasks.id` ON DELETE CASCADE |
| `submitted_by_id` | `UUID` | NO | FK → `users.id` ON DELETE RESTRICT |
| `description` | `TEXT` | YES |  |
| `voice_metadata` | `TEXT` | YES |  |
| `status` | `VARCHAR(9)` | NO |  |
| `reviewed_at` | `DATETIME` | YES |  |
| `reviewed_by_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `review_comment` | `TEXT` | YES |  |
| `resubmission_of_id` | `UUID` | YES | FK → `field_submissions.id` ON DELETE SET NULL |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

### `field_submission_photos`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `field_submission_id` | `UUID` | NO | FK → `field_submissions.id` ON DELETE CASCADE |
| `attachment_id` | `UUID` | NO | FK → `attachments.id` ON DELETE CASCADE |
| `direction` | `VARCHAR(6)` | YES |  |
| `ai_metadata` | `TEXT` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_field_submission_photo_attachment: `['attachment_id']`

### `photo_categories`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `name` | `VARCHAR(100)` | NO |  |
| `code` | `VARCHAR(80)` | NO |  |
| `project_id` | `UUID` | YES | FK → `projects.id` ON DELETE CASCADE |
| `is_system` | `BOOLEAN` | NO |  |
| `active` | `BOOLEAN` | NO |  |
| `created_by_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

### `photo_category_assignments`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `field_submission_photo_id` | `UUID` | NO | FK → `field_submission_photos.id` ON DELETE CASCADE |
| `category_id` | `UUID` | NO | FK → `photo_categories.id` ON DELETE RESTRICT |
| `assigned_by_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `source` | `VARCHAR(20)` | NO |  |
| `ai_confidence` | `NUMERIC(5, 4)` | YES |  |
| `ai_decision` | `VARCHAR(20)` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_photo_category_assignment: `['field_submission_photo_id', 'category_id']`

### `site_reports`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `task_id` | `UUID` | YES | FK → `tasks.id` ON DELETE SET NULL |
| `submitted_by_id` | `UUID` | NO | FK → `users.id` ON DELETE RESTRICT |
| `report_date` | `DATE` | NO |  |
| `summary_text` | `TEXT` | YES |  |
| `progress_percentage_reported` | `NUMERIC(5, 2)` | YES |  |
| `weather_conditions` | `VARCHAR(100)` | YES |  |
| `workers_count` | `INTEGER` | YES |  |
| `equipment` | `TEXT` | YES |  |
| `work_completed` | `TEXT` | YES |  |
| `work_in_progress` | `TEXT` | YES |  |
| `delays` | `TEXT` | YES |  |
| `issues_summary` | `TEXT` | YES |  |
| `notes` | `TEXT` | YES |  |
| `discipline_id` | `UUID` | YES | FK → `disciplines.id` ON DELETE SET NULL |
| `review_status` | `VARCHAR(30)` | NO |  |
| `reviewed_by_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `reviewed_at` | `DATETIME` | YES |  |
| `rejection_reason` | `TEXT` | YES |  |
| `voice_recording_id` | `UUID` | YES | FK → `voice_recordings.id` ON DELETE SET NULL |
| `site_visit_id` | `UUID` | YES | FK → `site_visits.id` ON DELETE SET NULL; UNIQUE |
| `voice_analysis_id` | `UUID` | YES | FK → `voice_analyses.id` ON DELETE SET NULL |
| `template_id` | `UUID` | YES | FK → `site_report_templates.id` ON DELETE SET NULL |
| `template_version` | `INTEGER` | NO |  |
| `template_snapshot` | `JSONB` | YES |  |
| `structured_data` | `JSONB` | YES |  |
| `source_trace` | `JSONB` | YES |  |
| `missing_required_fields` | `JSONB` | YES |  |
| `report_version` | `INTEGER` | NO |  |
| `acknowledged_by_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `acknowledged_at` | `DATETIME` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_site_report_voice_analysis: `['voice_analysis_id']`

### `site_report_templates`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `company_id` | `UUID` | YES | FK → `companies.id` ON DELETE CASCADE |
| `project_id` | `UUID` | YES | FK → `projects.id` ON DELETE CASCADE |
| `name` | `VARCHAR(120)` | NO |  |
| `language` | `VARCHAR(2)` | NO |  |
| `version` | `INTEGER` | NO |  |
| `is_active` | `BOOLEAN` | NO |  |
| `fields` | `JSONB` | NO |  |
| `docx_storage_key` | `VARCHAR(500)` | YES |  |
| `docx_filename` | `VARCHAR(255)` | YES |  |
| `docx_placeholders` | `JSONB` | YES |  |
| `created_by_id` | `UUID` | NO | FK → `users.id` ON DELETE RESTRICT |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_project_site_report_template_version: `['project_id', 'name', 'version']`
- check ck_site_report_template_single_scope: `(company_id IS NOT NULL AND project_id IS NULL) OR (company_id IS NULL AND project_id IS NOT NULL)`
- unique uq_site_report_template_version: `['company_id', 'name', 'version']`

### `voice_recordings`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `recorded_by_id` | `UUID` | NO | FK → `users.id` ON DELETE RESTRICT |
| `linked_task_id` | `UUID` | YES | FK → `tasks.id` ON DELETE SET NULL |
| `audio_file_url` | `VARCHAR(500)` | NO |  |
| `duration_seconds` | `INTEGER` | YES |  |
| `transcript_text` | `TEXT` | YES |  |
| `transcript_language` | `VARCHAR(10)` | YES |  |
| `confidence_score` | `NUMERIC(5, 4)` | YES |  |
| `status` | `VARCHAR(12)` | NO |  |
| `processing_error` | `TEXT` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

### `voice_analyses`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `user_id` | `UUID` | NO | FK → `users.id` ON DELETE RESTRICT |
| `task_id` | `UUID` | YES | FK → `tasks.id` ON DELETE SET NULL |
| `field_submission_id` | `UUID` | YES | FK → `field_submissions.id` ON DELETE SET NULL |
| `audio_attachment_id` | `UUID` | YES | FK → `attachments.id` ON DELETE SET NULL; UNIQUE |
| `duration_seconds` | `INTEGER` | YES |  |
| `role_at_recording_time` | `VARCHAR(40)` | YES |  |
| `idempotency_key` | `VARCHAR(100)` | YES |  |
| `row_version` | `INTEGER` | NO |  |
| `raw_transcript` | `TEXT` | YES |  |
| `normalized_transcript` | `TEXT` | YES |  |
| `detected_language` | `VARCHAR(30)` | YES |  |
| `status` | `VARCHAR(22)` | NO |  |
| `structured_result` | `JSONB` | YES |  |
| `provider_metadata` | `JSONB` | YES |  |
| `error_code` | `VARCHAR(80)` | YES |  |
| `error_detail` | `TEXT` | YES |  |
| `retry_count` | `INTEGER` | NO |  |
| `completed_at` | `DATETIME` | YES |  |
| `confirmation_status` | `VARCHAR(19)` | NO |  |
| `confirmed_at` | `DATETIME` | YES |  |
| `confirmed_by_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `action_results` | `JSONB` | YES |  |
| `retention_policy` | `VARCHAR(30)` | NO |  |
| `is_saved_update` | `BOOLEAN` | NO |  |
| `update_category` | `VARCHAR(40)` | YES |  |
| `saved_at` | `DATETIME` | YES |  |
| `correction_history` | `JSONB` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_voice_analysis_user_idempotency: `['user_id', 'idempotency_key']`
- unique : `['audio_attachment_id']`

### `voice_action_drafts`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `voice_analysis_id` | `UUID` | NO | FK → `voice_analyses.id` ON DELETE CASCADE |
| `client_action_id` | `VARCHAR(80)` | NO |  |
| `sequence` | `INTEGER` | NO |  |
| `action_type` | `VARCHAR(60)` | NO |  |
| `target_entity_type` | `VARCHAR(40)` | YES |  |
| `target_entity_id` | `UUID` | YES |  |
| `extracted_payload` | `JSONB` | NO |  |
| `user_edited_payload` | `JSONB` | YES |  |
| `target_snapshot` | `JSONB` | YES |  |
| `confidence` | `NUMERIC(5, 4)` | NO |  |
| `missing_fields` | `JSONB` | NO |  |
| `warnings` | `JSONB` | NO |  |
| `risk_level` | `VARCHAR(20)` | NO |  |
| `required_evidence` | `JSONB` | NO |  |
| `selected_for_execution` | `BOOLEAN` | NO |  |
| `execution_status` | `VARCHAR(30)` | NO |  |
| `execution_error` | `TEXT` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_voice_action_draft_client_id: `['voice_analysis_id', 'client_action_id']`

### `voice_clarifications`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `voice_analysis_id` | `UUID` | NO | FK → `voice_analyses.id` ON DELETE CASCADE |
| `voice_action_draft_id` | `UUID` | YES | FK → `voice_action_drafts.id` ON DELETE SET NULL |
| `sequence` | `INTEGER` | NO |  |
| `field_path` | `VARCHAR(300)` | NO |  |
| `question_ar` | `TEXT` | NO |  |
| `question_en` | `TEXT` | NO |  |
| `expected_answer_type` | `VARCHAR(40)` | NO |  |
| `options` | `JSONB` | NO |  |
| `answer_text` | `TEXT` | YES |  |
| `answer_audio_attachment_id` | `UUID` | YES | FK → `attachments.id` ON DELETE SET NULL |
| `answer_source` | `VARCHAR(20)` | YES |  |
| `answered_at` | `DATETIME` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_voice_clarification_sequence: `['voice_analysis_id', 'sequence']`

### `voice_execution_logs`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `voice_analysis_id` | `UUID` | NO | FK → `voice_analyses.id` ON DELETE CASCADE |
| `voice_action_draft_id` | `UUID` | NO | FK → `voice_action_drafts.id` ON DELETE CASCADE |
| `actor_user_id` | `UUID` | NO | FK → `users.id` ON DELETE RESTRICT |
| `action_type` | `VARCHAR(60)` | NO |  |
| `target_type` | `VARCHAR(40)` | YES |  |
| `target_id` | `UUID` | YES |  |
| `before_state` | `JSONB` | YES |  |
| `after_state` | `JSONB` | YES |  |
| `result` | `VARCHAR(30)` | NO |  |
| `error` | `TEXT` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

### `ai_action_versions`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `actor_user_id` | `UUID` | NO | FK → `users.id` ON DELETE RESTRICT |
| `voice_analysis_id` | `UUID` | YES | FK → `voice_analyses.id` ON DELETE SET NULL |
| `parent_action_id` | `UUID` | YES | FK → `ai_action_versions.id` ON DELETE RESTRICT |
| `reverted_action_id` | `UUID` | YES | FK → `ai_action_versions.id` ON DELETE RESTRICT |
| `source` | `VARCHAR(40)` | NO |  |
| `intent` | `VARCHAR(80)` | NO |  |
| `original_input` | `TEXT` | YES |  |
| `ai_interpretation` | `JSONB` | NO |  |
| `final_command` | `JSONB` | NO |  |
| `entity_type` | `VARCHAR(50)` | NO |  |
| `entity_id` | `UUID` | NO |  |
| `before_state` | `JSONB` | YES |  |
| `after_state` | `JSONB` | YES |  |
| `approval_info` | `JSONB` | NO |  |
| `result` | `VARCHAR(30)` | NO |  |
| `error` | `TEXT` | YES |  |
| `request_id` | `VARCHAR(160)` | NO |  |
| `correlation_id` | `VARCHAR(160)` | NO |  |
| `undo_policy` | `VARCHAR(40)` | NO |  |
| `metadata_json` | `JSONB` | NO |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_ai_action_actor_request: `['actor_user_id', 'request_id']`

### `domain_events`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `event_type` | `VARCHAR(80)` | NO |  |
| `entity_type` | `VARCHAR(50)` | NO |  |
| `entity_id` | `UUID` | NO |  |
| `entity_version` | `VARCHAR(160)` | YES |  |
| `actor_user_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `schema_version` | `INTEGER` | NO |  |
| `correlation_id` | `VARCHAR(160)` | NO |  |
| `causation_id` | `UUID` | YES | FK → `domain_events.id` ON DELETE SET NULL |
| `idempotency_key` | `VARCHAR(180)` | NO |  |
| `changed_fields_json` | `JSONB` | NO |  |
| `payload_json` | `JSONB` | NO |  |
| `sensitivity` | `VARCHAR(30)` | NO |  |
| `status` | `VARCHAR(30)` | NO |  |
| `processing_attempts` | `INTEGER` | NO |  |
| `processed_at` | `DATETIME` | YES |  |
| `error` | `TEXT` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_domain_event_project_idempotency: `['project_id', 'idempotency_key']`

### `ai_provider_calls`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | YES | FK → `projects.id` ON DELETE SET NULL |
| `voice_analysis_id` | `UUID` | YES | FK → `voice_analyses.id` ON DELETE SET NULL |
| `correlation_id` | `VARCHAR(160)` | NO |  |
| `reason` | `VARCHAR(100)` | NO |  |
| `provider` | `VARCHAR(50)` | NO |  |
| `model` | `VARCHAR(100)` | NO |  |
| `latency_ms` | `INTEGER` | YES |  |
| `success` | `VARCHAR(20)` | NO |  |
| `input_tokens` | `INTEGER` | YES |  |
| `output_tokens` | `INTEGER` | YES |  |
| `error_code` | `VARCHAR(80)` | YES |  |
| `metadata_json` | `JSONB` | NO |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

### `domain_event_deliveries`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `event_id` | `UUID` | NO | FK → `domain_events.id` ON DELETE CASCADE |
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `handler_name` | `VARCHAR(120)` | NO |  |
| `handler_version` | `INTEGER` | NO |  |
| `status` | `VARCHAR(30)` | NO |  |
| `lease_owner` | `VARCHAR(160)` | YES |  |
| `lease_expires_at` | `DATETIME` | YES |  |
| `attempt_count` | `INTEGER` | NO |  |
| `max_attempts` | `INTEGER` | NO |  |
| `next_attempt_at` | `DATETIME` | YES |  |
| `lease_recovery_count` | `INTEGER` | NO |  |
| `last_error_code` | `VARCHAR(100)` | YES |  |
| `last_error_detail` | `TEXT` | YES |  |
| `started_at` | `DATETIME` | YES |  |
| `completed_at` | `DATETIME` | YES |  |
| `duration_ms` | `INTEGER` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_domain_event_delivery_handler: `['event_id', 'handler_name', 'handler_version']`

### `notifications`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `user_id` | `UUID` | NO | FK → `users.id` ON DELETE CASCADE |
| `title` | `VARCHAR(250)` | NO |  |
| `message` | `TEXT` | NO |  |
| `type` | `VARCHAR(16)` | NO |  |
| `status` | `VARCHAR(7)` | NO |  |
| `is_read` | `BOOLEAN` | NO |  |
| `read_at` | `DATETIME` | YES |  |
| `project_id` | `UUID` | YES | FK → `projects.id` ON DELETE SET NULL |
| `task_id` | `UUID` | YES | FK → `tasks.id` ON DELETE SET NULL |
| `related_entity_type` | `VARCHAR(50)` | YES |  |
| `related_entity_id` | `UUID` | YES |  |
| `category` | `VARCHAR(40)` | NO |  |
| `requires_action` | `BOOLEAN` | NO |  |
| `action_url` | `VARCHAR(500)` | YES |  |
| `priority` | `VARCHAR(20)` | NO |  |
| `dedupe_key` | `VARCHAR(200)` | YES |  |
| `message_key` | `VARCHAR(80)` | YES |  |
| `message_params_json` | `JSONB` | NO |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

### `device_tokens`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `user_id` | `UUID` | NO | FK → `users.id` ON DELETE CASCADE |
| `token` | `VARCHAR(512)` | NO |  |
| `platform` | `VARCHAR(7)` | NO |  |
| `device_id` | `VARCHAR(200)` | YES |  |
| `device_name` | `VARCHAR(200)` | YES |  |
| `app_version` | `VARCHAR(50)` | YES |  |
| `is_active` | `BOOLEAN` | NO |  |
| `last_used_at` | `DATETIME` | YES |  |
| `deactivated_reason` | `VARCHAR(200)` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

### `owner_requests`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `created_by_id` | `UUID` | NO | FK → `users.id` ON DELETE RESTRICT |
| `assigned_to_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `title` | `VARCHAR(250)` | NO |  |
| `description` | `TEXT` | NO |  |
| `category` | `VARCHAR(50)` | NO |  |
| `discipline` | `VARCHAR(50)` | YES |  |
| `floor` | `VARCHAR(120)` | YES |  |
| `room` | `VARCHAR(120)` | YES |  |
| `related_document_id` | `UUID` | YES | FK → `documents.id` ON DELETE SET NULL |
| `priority` | `VARCHAR(20)` | NO |  |
| `status` | `VARCHAR(40)` | NO |  |
| `response_text` | `TEXT` | YES |  |
| `clarification_text` | `TEXT` | YES |  |
| `acknowledged_at` | `DATETIME` | YES |  |
| `responded_at` | `DATETIME` | YES |  |
| `due_at` | `DATETIME` | YES |  |
| `converted_design_change_id` | `UUID` | YES | FK → `design_changes.id` ON DELETE SET NULL; UNIQUE |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique : `['converted_design_change_id']`

### `message_recipient_states`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `message_id` | `UUID` | NO | FK → `messages.id` ON DELETE CASCADE |
| `user_id` | `UUID` | NO | FK → `users.id` ON DELETE CASCADE |
| `delivered_at` | `DATETIME` | YES |  |
| `read_at` | `DATETIME` | YES |  |
| `acknowledged_at` | `DATETIME` | YES |  |
| `responded_at` | `DATETIME` | YES |  |
| `resolved_at` | `DATETIME` | YES |  |
| `response_status` | `VARCHAR(30)` | NO |  |
| `reminder_count` | `INTEGER` | NO |  |
| `id` | `UUID` | NO | PK |

**Constraints:**
- unique uq_message_recipient_state: `['message_id', 'user_id']`

### `reminder_rules`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `target_type` | `VARCHAR(40)` | NO |  |
| `priority` | `VARCHAR(20)` | NO |  |
| `first_reminder_minutes` | `INTEGER` | NO |  |
| `repeat_interval_minutes` | `INTEGER` | NO |  |
| `maximum_reminders` | `INTEGER` | NO |  |
| `escalation_recipient_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `quiet_hours_start` | `TIME` | YES |  |
| `quiet_hours_end` | `TIME` | YES |  |
| `enabled` | `BOOLEAN` | NO |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_reminder_rule_scope: `['project_id', 'target_type', 'priority']`

### `reminder_events`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `rule_id` | `UUID` | YES | FK → `reminder_rules.id` ON DELETE SET NULL |
| `target_type` | `VARCHAR(40)` | NO |  |
| `target_id` | `UUID` | NO |  |
| `recipient_id` | `UUID` | NO | FK → `users.id` ON DELETE CASCADE |
| `event_type` | `VARCHAR(30)` | NO |  |
| `sequence_number` | `INTEGER` | NO |  |
| `sent_at` | `DATETIME` | NO |  |
| `metadata_json` | `JSONB` | NO |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

### `site_visits`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `engineer_id` | `UUID` | NO | FK → `users.id` ON DELETE RESTRICT |
| `created_by_id` | `UUID` | NO | FK → `users.id` ON DELETE RESTRICT |
| `title` | `VARCHAR(250)` | NO |  |
| `scheduled_start` | `DATETIME` | NO |  |
| `scheduled_end` | `DATETIME` | NO |  |
| `visit_type` | `VARCHAR(50)` | NO |  |
| `location` | `VARCHAR(250)` | YES |  |
| `notes` | `TEXT` | YES |  |
| `status` | `VARCHAR(30)` | NO |  |
| `reschedule_reason` | `TEXT` | YES |  |
| `completed_at` | `DATETIME` | YES |  |
| `cancelled_at` | `DATETIME` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- check ck_site_visit_time_order: `scheduled_end > scheduled_start`

### `site_visit_participants`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `site_visit_id` | `UUID` | NO | FK → `site_visits.id` ON DELETE CASCADE |
| `user_id` | `UUID` | NO | FK → `users.id` ON DELETE CASCADE |
| `response_status` | `VARCHAR(20)` | NO |  |
| `notified_at` | `DATETIME` | YES |  |
| `id` | `UUID` | NO | PK |

**Constraints:**
- unique uq_site_visit_participant: `['site_visit_id', 'user_id']`

### `ai_insight_sources`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `insight_id` | `UUID` | NO | FK → `ai_insights.id` ON DELETE CASCADE |
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `source_type` | `VARCHAR(50)` | NO |  |
| `source_id` | `UUID` | NO |  |
| `source_label` | `VARCHAR(250)` | YES |  |
| `source_state` | `VARCHAR(30)` | NO |  |
| `source_version` | `VARCHAR(120)` | YES |  |
| `snapshot_hash` | `VARCHAR(64)` | NO |  |
| `is_valid` | `BOOLEAN` | NO |  |
| `invalidated_at` | `DATETIME` | YES |  |
| `invalidation_reason` | `TEXT` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

**Constraints:**
- unique uq_ai_insight_source: `['insight_id', 'source_type', 'source_id']`

### `agent_runs`

| Column | SQL type | Null | Key / FK / unique |
|---|---|---:|---|
| `project_id` | `UUID` | NO | FK → `projects.id` ON DELETE CASCADE |
| `agent_name` | `VARCHAR(80)` | NO |  |
| `trigger_type` | `VARCHAR(30)` | NO |  |
| `trigger_event_id` | `UUID` | YES | FK → `domain_events.id` ON DELETE SET NULL |
| `trigger_reason` | `TEXT` | YES |  |
| `actor_user_id` | `UUID` | YES | FK → `users.id` ON DELETE SET NULL |
| `status` | `VARCHAR(30)` | NO |  |
| `error_code` | `VARCHAR(60)` | YES |  |
| `error` | `TEXT` | YES |  |
| `tool_calls_json` | `JSONB` | NO |  |
| `finding_codes_json` | `JSONB` | NO |  |
| `insight_ids_json` | `JSONB` | NO |  |
| `finding_count` | `INTEGER` | NO |  |
| `highest_confidence` | `FLOAT` | YES |  |
| `duration_ms` | `INTEGER` | YES |  |
| `started_at` | `DATETIME` | YES |  |
| `completed_at` | `DATETIME` | YES |  |
| `id` | `UUID` | NO | PK |
| `created_at` | `DATETIME` | NO |  |
| `updated_at` | `DATETIME` | NO |  |

## Relationship and ERD details

The JSON foreign key edges are authoritative ORM FK associations. Cardinality rule: many-to-one from each FK-bearing row to its referenced row; nullable FK means optional many-to-one; unique FK limits the child relation to at most one per referenced row. Parent-side collections are zero-to-many unless unique. SQLAlchemy relationship attributes are in each model module named in `backend/app/models`; `back_populates` pairs and `secondary=` associations define navigable ORM relationships. Junctions: `task_assignees` composite PK task/user; `role_permissions`; `user_disciplines`; `project_member_disciplines`; `design_change_affected_disciplines`; `conversation_participants`; `site_visit_participants`; `field_submission_photos`; `photo_category_assignments`; `document_party_shares`; project membership and consultant reviewer rows. `task_dependencies` is a directed task→task edge. `ifc_entity_links` and `audit_logs.entity_type/entity_id`, attachments entity references, and similar typed entity IDs are polymorphic and not FK-enforced. Inspect `models/{task,rbac,project,design_change,message,collaboration,field_submission,ifc,attachment,audit_log}.py` for relationship declarations. The ORM mapper emitted a warning for a cycle between `design_changes` and `owner_requests`; both FKs are exported but sorted migration ordering is not evidence of live schema.

## CLS-01 Core project and task classes

Actual classes (attributes are mapped columns, with types and nullability in the table inventory): `Project`, `ProjectMember`, `ProjectConsultantReviewer`, `ProjectViewState` (`backend/app/models/project.py`); `Task`, `TaskDependency`, `TaskRescheduleLog`, `TaskComment`, `TaskReview` (`models/task.py`); `Milestone` (`models/milestone.py`); `User`, `EngineerProfile` (`models/user.py`). `Project` composes member/task/milestone/report/document collections via ORM cascades; `Task` has assignees through `task_assignees`, dependencies in both predecessor/successor directions, comments, reviews and reschedule logs. `Task.assignee_ids` property returns UUID list; `Project.__repr__`, `Task.__repr__`.

Task route functions, not a service class (`backend/app/api/tasks.py`): `_get_task_or_403(task_id,db,current_user): Task` line 134; `_is_project_manager(db,user,project_id): bool` 156; `_require_task_work(...) -> None` 169; `_can_consult_task(...) -> bool` 185; `_can_review_task(...) -> bool` 189; `_validate_dependency_ids(...)` 370; `_ensure_dependencies_complete(...)` 411; `create_task(TaskCreate,db,current_user)` 627; `update_task(task_id,TaskUpdate,db,current_user)` 696; `update_task_progress(task_id,TaskProgressUpdate,db,current_user)` 938; `start_task(task_id,db,current_user)` 1005; `start_rework(...)` 1042; `report_task_blocker(...)` 1133; `resume_after_blocker(...)` 1202; `submit_task_for_review(...)` 1228; `complete_execution_without_review(...)` 1344; `start_task_review(...)` 1374; `approve_task(...)` 1412; `reject_task(...)` 1469; `request_task_clarification(...)` 1534; `respond_to_task_clarification(...)` 1570. Shared `task_progress_service.update_task_progress(*,db,current_user,task_id,progress_percentage,note,source,audit_metadata,commit)->Task`, `validate_progress_change(...)->None` (`backend/app/services/task_progress_service.py:18-124`). Consultant review policy functions `normalize_discipline`, `assignment_allows_review`, `rejected_work_can_be_resubmitted`, `dependency_approval_is_satisfied` (`consultant_approval_policy.py:12-63`).

## CLS-02 Retrieval and assistant classes

`VectorStore` is a Protocol with `add_chunks`, `search`, `delete_source`; `PgVectorStore` implements those operations; `ChunkSource`, `PreparedChunk`, `ScoredChunk` are frozen dataclasses (`backend/app/services/rag/store.py:58-188,220-397`). `EmbeddingService(client=None,model=None)` methods `model`, `_configured_client`, `embed(texts)->EmbeddingResult`, `embed_one(text)->list[float]` (`rag/embeddings.py:32-122`). `RetrievedChunk` has `source_type`; standalone `retrieve(db,*,project_id,readable_document_ids,readable_ingested_file_ids,query,k,embedding_service,store)->list[RetrievedChunk]` (`rag/retrieval.py:49-152`). `AnswerService(client=None,model=None)` exposes `model`, `_configured_client`, `answer(question,chunks)->Answer`; `Citation` and `Answer` dataclasses (`rag/answering.py:101-398`). `Conflict` dataclass and standalone `validate(reply,chunks,question)->(outcome,used,conflicts)` (`rag/validation.py:37-177`). `KnowledgeSource`, `RoutingDecision` (property `needs_document_retrieval`, `as_json`), `SourceAvailability`, and standalone `route_question(question,availability)->RoutingDecision` (`services/knowledge_router.py:49-254`). Voice side: `VoiceRoute` enum, `RouteDecision` dataclass/property, `route_request(result)` and `needs_progress_draft(result)` (`voice_router.py:51-304`); `VoiceRulesEngine.validate(db,command,draft,actor)->SuggestedAction`, `_validated_assignees`, `_validated_task`, `execute(db,command,actor)->list[dict]`, `_task_state` (`voice_rules_engine.py:40-413`). These are actual classes/functions; no generic “RAG service” or “assistant service” class is asserted.

## State machines and workflow details

**Task status:** enum values in `backend/app/models/enums.py:60-67`: BACKLOG, TODO, IN_PROGRESS, UNDER_REVIEW, REWORK_REQUIRED, BLOCKED, DONE, CANCELLED. Route guards, not enum, define edges. Creation accepts BACKLOG/TODO only (`api/tasks.py:626-637`). Start endpoint accepts TODO only, checks dependencies and unresolved blocker, then IN_PROGRESS (`1005-1024`). Backlog can be moved by PM generic update; engineer status update permits only IN_PROGRESS from TODO or REWORK_REQUIRED (`696-763`). Progress above zero can promote BACKLOG/TODO/REWORK_REQUIRED to IN_PROGRESS (`938-972`), subject to assignment, dependency and progress checks. BLOCKED is entered by reporting an eligible blocker (`1133-1172`); resume requires all blocker Issues resolved and dependencies done, then IN_PROGRESS (`1202-1223`). CANCELLED exists in enum and generic PM update can set it; there is no dedicated cancel route or transition graph; terminal task states prevent adding blocker (`1141`). DONE via reviewer approve (`1412-1465`) or separate no-review completion endpoint, which requires `review_required=false`, IN_PROGRESS, 100% (`1344-1371`). Generic task PUT prohibits newly setting DONE/UNDER_REVIEW (`719-720`).

**Review status:** independent free-string fields `Task.review_status` and `TaskReview.status`. Submission makes task UNDER_REVIEW and review `pending`; reviewer claim changes both to `in_review`; clarification request sets review/task `clarification_requested`, submitter response resets to `pending`; approve sets review `approved` and task DONE/review_status approved; reject sets review rejected and task REWORK_REQUIRED/review_status rejected. Each review row preserves submission number and resubmission link; active review uniqueness is guarded in route and IntegrityError (`api/tasks.py:1228-1316,1374-1599`).

**Unified file processing vs RAG indexing:** `IngestedFile.status` transition table is explicit in `services/ingestion/state.py:13-55`: UPLOADED→VALIDATING/FAILED; VALIDATING→CLASSIFIED/FAILED; CLASSIFIED→QUEUED/FAILED; QUEUED→PROCESSING/READY/PARTIAL/FAILED; PROCESSING→READY/PARTIAL/FAILED; READY/PARTIAL/FAILED→QUEUED retry. Invalid edge raises `InvalidTransition`. Processor exception settles FAILED; unsupported extraction may be PARTIAL (`pipeline.py:283-343`). Separate `index_status` on both Document and IngestedFile is NOT_INDEXED→INDEXING→READY/FAILED, with force/reaper recovery of stale INDEXING; ownership is checked (`rag/ingestion.py:74-228,352-462`). `IngestionJob.status` is attempt metadata QUEUED/RUNNING/COMPLETED/FAILED, not the file lifecycle. `BackgroundJob` is a third machine.

**Site reports:** manual create endpoint is `POST /site-reports` (inspect `backend/app/api/site_reports.py` around create function); it checks project permission/access, template scope, maps supplied structured fields into a snapshot, calculates required fields, creates a draft/submitted row. Draft owner can edit only while `review_status == draft`; invalid fields/template scope rejected. Submission requires no missing required fields; records acknowledgement user/time and alerts PM. Verification/rejection endpoints require site-report verify authority; report review status and rejection reason are persisted; correction is by author editing draft or after returned/rejected route as allowed by handler. Exact status strings are free-form (`SiteReport.review_status`), not enum. Voice-assisted path `POST /api/v1/voice/commands/{id}/site-report-draft` creates a draft from saved voice command using `active_template`, `voice_report_values`, provenance trace with confidence `ai_extracted_unconfirmed`, computes missing fields, applies mappings; user edits via `mark_user_edits` change trace to explicit_user_edit/confirmed. Voice is a draft proposal and does not itself verify. Functions: `services/site_report_generation.py:48-201`; API voice `api/voice.py:598-673`; manual/report routes `api/site_reports.py`.

**DesignChange workflow distinct from IFC comparison:** `DesignChangeStatus` enum PROPOSED, UNDER_REVIEW, APPROVED, REJECTED, IMPLEMENTED (`models/enums.py`). Create starts PROPOSED (`api/design_changes.py:146-174`); discipline acknowledgements update association rows; when all affected disciplines acknowledge, status becomes UNDER_REVIEW (`229-265`); separate permission-checked approve/reject endpoints set APPROVED/REJECTED (`269-328`); implementation endpoint only proposer and PROPOSED/REJECTED guard (around 340-370) moves to IMPLEMENTED. This is not the IFC comparison graph.

**IFC comparison workflow:** API creates comparison between base/target versions in same model group; service sets RUNNING, diffs elements by GlobalId and property/quantity/location/geometry/identity changes, persists IFCChangeRecord, builds impact suggestions, settles READY (`services/ifc_processing_service.py:478-755`; routes `api/ifc.py` around comparisons). Human impact review accepts ACKNOWLEDGED/DISMISSED; separate task/issue links can inform impact. IFC comparison status is independent of DesignChange status. No direct code link was found that automatically creates/advances a DesignChange from IFC comparison.

## Caveat

`CONSTRIX_ORM_SCHEMA.json` is machine-readable imported ORM metadata with all 83 tables and every column, SQLAlchemy type, nullability, PK/FK/unique marker, FK target/on-delete, and table constraints. It is not a database dump. The supplementary Markdown inventory is generated from the same ORM metadata. Alembic migrations may describe historical/transitional shapes; live PostgreSQL remained unavailable. No app code, schema or runtime behavior was changed.
