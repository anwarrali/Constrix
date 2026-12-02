"""Preview what the Project Intelligence Agent finds, without storing anything.

Usage (inside the backend container, where the model provider is reachable):

    PYTHONPATH=. python scripts/preview_project_intelligence.py <pm-email> [project-name-fragment]

Runs with the given project manager's authority and `persist=False`, so no
finding is stored and nobody is notified. Prints the verified findings.
"""
import json
import sys

from app.db.database import SessionLocal
from app.models.project import Project
from app.models.user import User
from app.services.agents import registry
from app.services.agents.runtime import run_agent


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    db = SessionLocal()
    try:
        manager = db.query(User).filter(User.email == sys.argv[1]).first()
        query = db.query(Project)
        if len(sys.argv) > 2:
            query = query.filter(Project.name.ilike(f"%{sys.argv[2]}%"))
        project = query.first()
        if manager is None or project is None:
            print("No such user or project")
            return 1
        agent = registry.PROJECT_INTELLIGENCE_AGENT
        registry.BY_NAME.setdefault(agent.name, agent)  # preview works with the flag off
        run = run_agent(db, user=manager, project_id=project.id, name=agent.name, persist=False)
        db.rollback()
        out = run.as_json()
        print(json.dumps({
            "project": project.name, "ok": out["ok"], "completeness": out["completeness"],
            "durationMs": out["durationMs"],
            "findings": [{
                "code": f["code"], "certainty": f["certainty"], "severity": f["severity"],
                "confidence": f["confidence"], "title": f["title"], "description": f["description"],
                "reason": f["reason"], "recommendedAction": f["recommendedAction"],
                "arabic": f["affected"].get("ar"), "disciplines": f["affected"].get("disciplines"),
                "evidence": [{"source": e["sourceType"], "label": e["label"],
                              "quote": e["detail"].get("quote")} for e in f["evidence"]],
            } for f in out["findings"]],
        }, ensure_ascii=False, indent=2))
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
