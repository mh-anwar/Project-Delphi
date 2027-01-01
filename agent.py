"""JSON commands for an interactive job-search agent. No model, browser or submission client."""
import argparse
import json
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import sources
import store
from config import ROOT
from draft import plan_fields
from shortlist import discover, valid_url
from surf import prepare

DRAFTS = ROOT / "agent_drafts"


def payload():
    data = json.load(sys.stdin)
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object on stdin")
    return data


def track(data):
    url = data.get("url")
    if not valid_url(url):
        raise ValueError("Expected a public posting URL with http or https and no credentials")
    company, title = data.get("company"), data.get("title")
    if not all(isinstance(s, str) and s.strip() for s in (company, title)):
        raise ValueError("Expected a company and title")
    locations, description = data.get("locations", []), data.get("description", "")
    if not isinstance(locations, list) or not all(isinstance(s, str) for s in locations):
        raise ValueError("Expected a list of locations")
    if not isinstance(description, str):
        raise ValueError("Expected a text description")
    job = sources._job("agent", company.strip(), title.strip(), locations, url, description=description)
    existing = store.get_job(job["id"])
    if existing:
        if store._key(company, title) != store._key(existing["company"], existing["title"]):
            raise ValueError("This link already identifies a different role. Use the direct posting URL.")
        # Public lists often lack a description. Keep the original job metadata and any resolved URL.
        if description and not existing.get("description"):
            existing["description"] = description
            store.update_job(existing)
    store.track_job(job)
    return existing or job


def save_draft(job, kind):
    job_id = job["id"]
    text = sys.stdin.read()
    if not text.strip():
        raise ValueError("Empty draft")
    DRAFTS.mkdir(mode=0o700, exist_ok=True)
    # Keep earlier versions and the applicant's original files intact.
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    with tempfile.NamedTemporaryFile(mode="w", dir=DRAFTS, encoding="utf8", delete=False,
                                     prefix=f"{job_id}-{kind}-{stamp}-", suffix=".txt") as f:
        f.write(text)
    store.track_job(job)
    return {"draft": str(Path(f.name).relative_to(ROOT)), "job_id": job_id}


def summary(job):
    review = store.get_review(job["id"])
    return {**{k: job[k] for k in ("id", "title", "company", "locations", "url")},
            **{k: review[k] for k in ("outcome", "score", "verdict", "why")}}


def details(job):
    job_id = job["id"]
    return {"job": job, "review": store.get_review(job_id),
            "already_applied": bool(store.already_applied(job)),
            "drafts": sorted(str(p.relative_to(ROOT)) for p in DRAFTS.glob(f"{job_id}-*.txt"))}


def run(args):
    if args.command == "discover":
        return discover(args.limit, include_jobspy=args.jobspy)
    if args.command == "track":
        return details(track(payload()))
    if args.command == "list":
        return [summary(j) for j in store.list_tracked(args.limit, args.outcome)]
    if args.command == "prepare":
        return prepare(payload())
    if args.command == "plan":
        data = payload()
        return plan_fields(data.get("fields"), data.get("answers", []))

    job_id = args.id
    if not re.fullmatch("[0-9a-f]{16}", job_id) or not (job := store.get_job(job_id)):
        raise ValueError("Unknown job ID")
    if args.command == "review":
        data = payload()
        store.save_review(job_id, data.get("score"), data.get("why"), data.get("gaps", []))
    elif args.command == "note":
        store.add_note(job_id, sys.stdin.read())
    elif args.command == "outcome":
        store.set_outcome(job_id, args.outcome)
    elif args.command == "draft":
        return save_draft(job, args.kind)
    return details(job)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    search = commands.add_parser("discover", help="Search public internship lists with Delphi's filters")
    search.add_argument("--limit", type=int, default=10)
    search.add_argument("--jobspy", action="store_true", help="Also search LinkedIn and Indeed via JobSpy")
    commands.add_parser("track", help="Save a posting from JSON on stdin (company, title, url)")
    listing = commands.add_parser("list", help="Recent tracked jobs, most recent change first")
    listing.add_argument("--outcome", choices=store.OUTCOMES)
    listing.add_argument("--limit", type=int, default=20)
    commands.add_parser("plan", help="Check a JSON form snapshot and proposed answers from stdin")
    commands.add_parser("prepare", help="Recheck a reviewed field and prepare one AgentSurf step")
    for command, help_text in [
            ("show", "Show the posting, review, notes and draft paths"),
            ("review", "Save fit from JSON on stdin (score 0–10, why, gaps)"),
            ("note", "Append a plain text note from stdin"),
            ("outcome", "Record an outcome reported by the user"),
            ("draft", "Save a new plain text draft from stdin")]:
        sub = commands.add_parser(command, help=help_text)
        sub.add_argument("id")
        if command == "draft":
            sub.add_argument("kind", choices=("resume", "cover-letter"))
        if command == "outcome":
            sub.add_argument("outcome", choices=store.OUTCOMES)
    args = parser.parse_args()
    try:
        result = run(args)
    except (ValueError, OSError, ImportError) as error:
        parser.error(str(error))
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
