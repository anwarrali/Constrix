from __future__ import annotations

import json
import re

import sqlalchemy as sa
from alembic import op

revision = "cff92f4479c8"
down_revision = "ae32c1d7e043"
branch_labels = None
depends_on = None


DISCIPLINE_LABELS = {
    "ELECTRICAL": "electrical installation",
    "MECHANICAL_HVAC": "mechanical / HVAC installation",
    "PLUMBING": "plumbing / sanitary installation",
    "FIRE_PROTECTION": "fire protection installation",
    "STRUCTURAL": "structural works",
}

_DISCIPLINE_RE = re.compile(r"^DISCIPLINE_(.+)_NOT_IN_IFC$")
_TASK_ELEMENTS_RE = re.compile(r"^TASK_(.+)_ELEMENTS_MISSING$")


def derive_backfill(insight_type: str, evidence: dict) -> tuple[str, dict] | None:
    evidence = evidence or {}

    match = _DISCIPLINE_RE.match(insight_type)
    if match:
        discipline = match.group(1)
        label = DISCIPLINE_LABELS.get(discipline)
        if label and evidence.get("discipline") == discipline and "matchedTaskCount" in evidence:
            return "DISCIPLINE_NOT_IN_IFC", {
                "discipline": discipline.replace("_", "/").lower(),
                "label": label,
                "taskCount": evidence["matchedTaskCount"],
            }
        return None

    match = _TASK_ELEMENTS_RE.match(insight_type)
    if match:
        category = match.group(1)
        if "taskIds" in evidence and "expectedIfcClasses" in evidence:
            return "TASK_ELEMENTS_MISSING", {
                "category": category.lower(),
                "taskCount": len(evidence["taskIds"]),
                "expectedClasses": ", ".join(sorted(evidence["expectedIfcClasses"])),
            }
        return None

    if insight_type == "IFC_PROJECT_NAME_MISMATCH":
        if "platformProjectName" in evidence:
            return "IFC_PROJECT_NAME_MISMATCH", {"projectName": evidence["platformProjectName"]}
        return None

    return None


def run_backfill(bind) -> int:
    rows = bind.execute(sa.text(
        "SELECT id, insight_type, evidence_json, message_params_json "
        "FROM ai_insights WHERE message_key IS NULL OR message_key = ''"
    )).mappings().all()

    for row in rows:
        evidence = row["evidence_json"] or {}
        derived = derive_backfill(row["insight_type"], evidence)
        if derived is not None:
            message_key, params = derived
        else:
            message_key, params = row["insight_type"], evidence

        existing_params = row["message_params_json"] or {}
        new_params = existing_params if existing_params else params

        bind.execute(
            sa.text(
                "UPDATE ai_insights "
                "SET message_key = :message_key, message_params_json = CAST(:params AS jsonb) "
                "WHERE id = :id"
            ),
            {
                "message_key": message_key,
                "params": json.dumps(new_params),
                "id": row["id"],
            },
        )

    return len(rows)


def upgrade() -> None:
    run_backfill(op.get_bind())


def downgrade() -> None:
    pass
