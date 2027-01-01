"""Run Delphi's local review commands only after a Blood decision."""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
ROOT = PACKAGE.parent


def agent(*argv, stdin=""):
    return json.loads(subprocess.run(
        [sys.executable, str(ROOT / "agent.py"), *argv],
        cwd=ROOT, text=True, input=stdin, stdout=subprocess.PIPE, check=True,
    ).stdout)


def guard(args, record):
    # The caller supplies intent. Never copy arbitrary posting or review keys
    # into the request, including fields called "approved" or "command".
    review = record["review"]
    request = {
        "id": record["job"]["id"], "requested_id": args.id,
        "score": review["score"], "outcome": review["outcome"], "gaps": len(review["gaps"]),
        "already_applied": record["already_applied"], "has_draft": bool(record["drafts"]),
        "command": args.command, "argument": args.argument,
        "approved": args.approved, "repeat": args.repeat, "reported": args.reported,
    }
    decision = json.loads(subprocess.run(
        ["blood", "run"], cwd=PACKAGE, text=True, input=json.dumps(request),
        stdout=subprocess.PIPE, check=True, timeout=60,
    ).stdout)
    if not isinstance(decision, dict) or type(decision.get("allowed")) is not bool:
        raise ValueError("Invalid Blood decision")
    return decision


def run(args):
    if not re.fullmatch("[0-9a-f]{16}", args.id):
        raise ValueError("Expected a 16-character lowercase hex job ID")
    decision = guard(args, agent("show", args.id))
    response = {"job_id": args.id, "decision": decision}
    if not decision["allowed"] or args.command == "show" or args.check:
        return response

    # Each branch names a local agent.py command. Never execute output strings
    # from the decision, database, notes or form snapshot.
    if args.command in ("plan", "prepare"):
        # Preparation returns data for the caller to inspect. Never execute it.
        response["result"] = agent(args.command, stdin=sys.stdin.read())
    elif args.command == "draft":
        response["result"] = agent("draft", args.id, args.argument, stdin=sys.stdin.read())
    elif args.command in ("review", "note"):
        agent(args.command, args.id, stdin=sys.stdin.read())
    elif args.command == "outcome":
        agent("outcome", args.id, args.argument)
    else:
        raise ValueError("Unsupported command")
    response["completed"] = args.command
    return response


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=("show", "review", "draft", "plan", "prepare", "note", "outcome"))
    parser.add_argument("id")
    parser.add_argument("argument", nargs="?", default="", help="Draft kind or reported outcome")
    parser.add_argument("--check", action="store_true", help="Check permission without running the action")
    parser.add_argument("--approved", action="store_true", help="The user requested this local write or reviewed field preparation")
    parser.add_argument("--repeat", action="store_true", help="The user requested repeat preparation")
    parser.add_argument("--reported", action="store_true", help="The user personally reported this outcome")
    try:
        result = run(parser.parse_args())
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        parser.error(str(error))
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["decision"]["allowed"] else 1


if __name__ == "__main__":
    sys.exit(main())
