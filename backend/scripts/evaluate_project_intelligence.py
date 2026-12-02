"""Measure the Project Intelligence Agent against problems we planted ourselves.

Builds a throwaway project with a specification document (indexed into
pgvector with real embeddings), tasks, site reports and a design change. Eight
problems are planted, each tied to one record that a correct finding must cite.
Two clean reports are added as controls. The agent runs in preview mode
(nothing stored, nobody notified), findings are matched to planted problems by
the records they cite, and the project is deleted afterwards.

    PYTHONPATH=. python scripts/evaluate_project_intelligence.py [--runs 3] [--json out.json]

Recall    = planted problems found / planted problems
Precision = findings that match a planted problem / all findings
A finding that matches no planted problem is not necessarily wrong (the model
may notice something real we did not plant), so precision here is a floor.
Needs OPENAI_API_KEY and network access to the provider.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import date, timedelta
from uuid import uuid4

from sqlalchemy import text

from app.db.database import SessionLocal
from app.models.design_change import DesignChange, DesignChangeAffectedDiscipline
from app.models.document import Document
from app.models.enums import (
    DesignChangeStatus, DocumentType, ProjectStatus, TaskStatus, UserStatus,
)
from app.models.project import Project, ProjectMember
from app.models.site_report import SiteReport
from app.models.task import Task
from app.models.user import User
from app.services import rbac
from app.services.agents import registry
from app.services.agents.runtime import run_agent
from app.services.rag.embeddings import EmbeddingService
from app.services.rag.store import ChunkSource, PgVectorStore, PreparedChunk

SPECIFICATION = [
    "Section 03 30 00 Cast-in-place concrete. All structural slabs and beams shall use "
    "concrete of strength class C35/45 minimum. Lower grades are not permitted for "
    "structural elements.",
    "Concrete cover to reinforcement shall be 40 mm for columns and beams and 50 mm for "
    "elements in contact with soil. Cover spacers shall be checked before every pour.",
    "Cube tests: one set of three cubes shall be taken for every 50 m3 of concrete placed, "
    "and at least one set per pour. Pours without cube samples shall be rejected.",
    "Section 01 35 00 Site safety. Every worker on scaffolding above 2 m shall wear a "
    "full-body harness attached to an anchor point at all times.",
    "Section 07 10 00 Waterproofing. The basement membrane shall be installed and "
    "inspected before backfilling. Backfill shall not start before inspection sign-off.",
]


def build(db, today: date) -> dict:
    suffix = uuid4().hex[:8]
    rbac.seed_disciplines(db)
    rbac.seed_roles(db)

    def person(name, role):
        user = User(full_name=name, email=f"eval-{name.lower()}-{suffix}@example.com",
                    hashed_password="x", status=UserStatus.ACTIVE)
        rbac.apply_template_role(db, user, role)
        db.add(user)
        return user

    manager = person("EvalManager", "project_manager")
    engineer = person("EvalSiteEngineer", "engineer")
    db.flush()
    project = Project(name=f"Evaluation Tower {suffix}", status=ProjectStatus.ACTIVE,
                      project_manager_id=manager.id, owner_id=manager.id,
                      location="Ramallah", project_type="Residential tower",
                      start_date=today - timedelta(days=90),
                      planned_end_date=today + timedelta(days=300))
    db.add(project)
    db.flush()
    db.add(ProjectMember(project_id=project.id, user_id=manager.id, is_active=True))
    db.add(ProjectMember(project_id=project.id, user_id=engineer.id, is_active=True,
                         is_site_engineer=True))

    def task(code, name, status, progress, start, end, description=""):
        row = Task(project_id=project.id, task_code=code, name=name, status=status,
                   progress_percentage=progress, description=description,
                   planned_start_date=today + timedelta(days=start),
                   planned_end_date=today + timedelta(days=end), created_by_id=manager.id)
        db.add(row)
        return row

    t = {
        "slab": task("T-101", "Pour level 1 structural slab", TaskStatus.IN_PROGRESS, 60, -10, 5,
                     "Formwork, reinforcement and concrete pour of the level 1 structural slab."),
        "blocks": task("T-102", "Ground floor blockwork", TaskStatus.IN_PROGRESS, 10, -5, 15,
                       "Internal and external blockwork walls, ground floor."),
        "columns": task("T-103", "Level 2 columns", TaskStatus.IN_PROGRESS, 40, -7, 7,
                        "Reinforcement, formwork and concrete for level 2 columns."),
        "facade": task("T-104", "Level 2 scaffolding and facade works", TaskStatus.IN_PROGRESS, 30, -3, 20,
                       "Scaffold erection and facade preparation at level 2."),
        "stair": task("T-105", "Stair core formwork", TaskStatus.IN_PROGRESS, 50, -6, 6,
                      "Formwork for the stair core walls at the current location."),
        "raft": task("T-106", "Raft foundation pour", TaskStatus.DONE, 100, -40, -30,
                     "Raft foundation concrete pour, 120 m3."),
        "precast": task("T-107", "Erect precast stair flights", TaskStatus.TODO, 0, 3, 8,
                        "Lift precast stair flights into place with the tower crane."),
        "waterproof": task("T-108", "Basement waterproofing membrane", TaskStatus.DONE, 100, -30, -20,
                           "Install and inspect the basement waterproofing membrane."),
        "mep": task("T-109", "First fix electrical level 1", TaskStatus.IN_PROGRESS, 45, -8, 10,
                    "Conduits and boxes for level 1."),
    }
    db.flush()

    def report(task_row, days_ago, **fields):
        row = SiteReport(project_id=project.id, task_id=task_row.id if task_row else None,
                         submitted_by_id=engineer.id, report_date=today - timedelta(days=days_ago),
                         review_status="submitted", **fields)
        db.add(row)
        return row

    r = {
        "grade": report(t["slab"], 1, work_completed="Level 1 slab poured today using C25/30 ready-mix "
                        "concrete, 85 m3. Truck tickets attached.", workers_count=18),
        "progress": report(t["blocks"], 1, work_completed="Ground floor blockwork fully completed, "
                           "100% of walls built and inspected.", workers_count=12),
        "cover": report(t["columns"], 2, work_in_progress="Level 2 column cages closed; 20 mm cover "
                        "spacers installed on all columns before formwork.", workers_count=9),
        "harness": report(t["facade"], 1, issues_summary="Observed three workers on the level 2 "
                          "scaffold without harnesses during facade preparation.", workers_count=7),
        "cubes": report(t["raft"], 30, work_completed="Raft foundation poured in one continuous pour, "
                        "120 m3. No cube samples were taken because the lab technician was absent.",
                        workers_count=22),
        "crane": report(None, 1, delays="Tower crane broke down this morning; supplier says the "
                        "replacement gearbox arrives in about two weeks. All lifting suspended.",
                        workers_count=15),
        "backfill": report(t["waterproof"], 2, work_in_progress="Backfilling around the basement "
                           "walls started today. Waterproofing membrane not delivered yet, so it "
                           "has not been installed.", workers_count=10),
        "control_1": report(t["mep"], 1, work_in_progress="First fix electrical level 1 at about 45%, "
                            "conduits in north wing done.", workers_count=6),
        "control_2": report(t["slab"], 3, work_in_progress="Level 1 slab reinforcement fixing, "
                            "about 60% complete.", workers_count=14),
    }
    change = DesignChange(project_id=project.id, title="Relocate stair core 1.2 m north",
                          description="Stair core moves 1.2 m north to clear the new lift shaft.",
                          reason="Lift shaft enlargement", source_discipline="ARCHITECTURAL",
                          proposed_by_id=manager.id, status=DesignChangeStatus.APPROVED,
                          expected_schedule_impact_days=5, task_id=t["stair"].id)
    db.add(change)
    db.flush()
    db.add(DesignChangeAffectedDiscipline(design_change_id=change.id, discipline="STRUCTURAL"))

    document = Document(project_id=project.id, uploaded_by_id=manager.id,
                        title="Project specification (concrete, safety, waterproofing)",
                        document_type=DocumentType.SPECIFICATION, file_url="/evaluation",
                        index_status="READY")
    db.add(document)
    db.flush()
    vectors = EmbeddingService().embed(SPECIFICATION)
    PgVectorStore().add_chunks(
        db, source=ChunkSource.from_document(document.id), project_id=project.id,
        chunks=[PreparedChunk(1, index, content, len(content.split()), vector)
                for index, (content, vector) in enumerate(zip(SPECIFICATION, vectors.vectors))],
        embedding_model=vectors.model, embedding_dim=vectors.dimension,
    )
    db.commit()

    # Each planted problem is identified by the record a correct finding must cite.
    planted = {
        "Concrete grade C25 used where the spec requires C35": {str(r["grade"].id)},
        "Blockwork reported complete while the task says 10%": {str(r["progress"].id)},
        "20 mm cover where the spec requires 40 mm": {str(r["cover"].id)},
        "Workers on scaffold without harness": {str(r["harness"].id)},
        "120 m3 poured with no cube samples": {str(r["cubes"].id)},
        "Crane down two weeks; crane-dependent task starts in 3 days": {str(r["crane"].id)},
        "Backfill started, membrane missing, task marked done": {str(r["backfill"].id)},
        "Approved stair core relocation not reflected in active formwork": {str(change.id)},
    }
    return {"project": project, "manager": manager, "users": [manager, engineer],
            "planted": planted, "controls": {str(r["control_1"].id), str(r["control_2"].id)}}


def cleanup(db, project_id, user_ids) -> None:
    db.rollback()
    params = {"p": [str(project_id)], "u": [str(value) for value in user_ids]}
    for statement in (
        "DELETE FROM document_chunks WHERE project_id = ANY(CAST(:p AS uuid[]))",
        "DELETE FROM documents WHERE project_id = ANY(CAST(:p AS uuid[]))",
        "DELETE FROM design_change_affected_disciplines WHERE design_change_id IN "
        "(SELECT id FROM design_changes WHERE project_id = ANY(CAST(:p AS uuid[])))",
        "DELETE FROM design_changes WHERE project_id = ANY(CAST(:p AS uuid[]))",
        "DELETE FROM site_reports WHERE project_id = ANY(CAST(:p AS uuid[]))",
        "DELETE FROM task_assignees WHERE task_id IN (SELECT id FROM tasks WHERE project_id = ANY(CAST(:p AS uuid[])))",
        "DELETE FROM tasks WHERE project_id = ANY(CAST(:p AS uuid[]))",
        "DELETE FROM ai_provider_calls WHERE project_id = ANY(CAST(:p AS uuid[]))",
        "DELETE FROM audit_logs WHERE project_id = ANY(CAST(:p AS uuid[])) OR actor_id = ANY(CAST(:u AS uuid[]))",
        "DELETE FROM project_members WHERE project_id = ANY(CAST(:p AS uuid[]))",
        "DELETE FROM projects WHERE id = ANY(CAST(:p AS uuid[]))",
        "DELETE FROM users WHERE id = ANY(CAST(:u AS uuid[]))",
    ):
        try:
            db.execute(text(statement), params)
            db.commit()
        except Exception as error:  # a table absent in this schema is not fatal
            db.rollback()
            # Only a table or column absent from this schema is expected.
            if not re.search(r'(relation|column) "[^"]+" does not exist', str(error)):
                print(f"cleanup warning: {statement[:60]}… {str(error)[:120]}", file=sys.stderr)


def score(findings, planted: dict, controls: set) -> dict:
    found = {name: [] for name in planted}
    unmatched, control_hits = [], []
    for finding in findings:
        cited = {e["sourceId"] for e in finding["evidence"]}
        matches = [name for name, keys in planted.items() if keys & cited]
        for name in matches:
            found[name].append(finding["title"])
        if not matches:
            unmatched.append(finding["title"])
        if cited & controls and not matches:
            control_hits.append(finding["title"])
    detected = sum(1 for titles in found.values() if titles)
    matched = sum(1 for f in findings
                  if {e["sourceId"] for e in f["evidence"]} & set().union(*planted.values()))
    return {
        "recall": detected / len(planted),
        "precision": matched / len(findings) if findings else 0.0,
        "detected": detected, "planted": len(planted), "findings": len(findings),
        "perProblem": {name: bool(titles) for name, titles in found.items()},
        "unmatched": unmatched, "controlFalseAlarms": control_hits,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--json", default=None)
    args = parser.parse_args()

    db = SessionLocal()
    world = build(db, date.today())
    agent = registry.PROJECT_INTELLIGENCE_AGENT
    registry.BY_NAME.setdefault(agent.name, agent)
    results = []
    try:
        for run in range(args.runs):
            started = time.monotonic()
            outcome = run_agent(db, user=world["manager"], project_id=world["project"].id,
                                name=agent.name, persist=False).as_json()
            db.rollback()
            result = score(outcome["findings"], world["planted"], world["controls"])
            result["seconds"] = round(time.monotonic() - started, 1)
            result["findingTitles"] = [f["title"] for f in outcome["findings"]]
            results.append(result)
            print(f"run {run + 1}: recall {result['recall']:.0%} "
                  f"({result['detected']}/{result['planted']}), precision {result['precision']:.0%} "
                  f"({result['findings']} findings), {result['seconds']}s")
            for name, hit in result["perProblem"].items():
                print(f"   {'FOUND ' if hit else 'missed'}  {name}")
            for title in result["unmatched"]:
                print(f"   extra   {title}")
    finally:
        cleanup(db, world["project"].id, [u.id for u in world["users"]])
        db.close()

    summary = {
        "runs": len(results),
        "meanRecall": round(sum(r["recall"] for r in results) / len(results), 3),
        "meanPrecision": round(sum(r["precision"] for r in results) / len(results), 3),
        "results": results,
    }
    print(f"mean recall {summary['meanRecall']:.0%}, mean precision {summary['meanPrecision']:.0%} "
          f"over {len(results)} run(s)")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as handle:
            json.dump(summary, handle, ensure_ascii=False, indent=2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
