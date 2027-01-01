# Delphi review workflow in Blood

Use this entry point for a job already tracked by Delphi. It requires Blood 0.0.29 on PATH and the Python environment used by `agent.py` (Python 3 and PyYAML). No bot, browser, model or application service is needed.

## Review one job

From the repository root, replace the sample ID with the ID returned by `agent.py track` or `agent.py discover`. Start with a read-only decision.

```sh
python3 blood/workflow.py show 0123456789abcdef
python3 blood/workflow.py draft 0123456789abcdef resume --check
```

A decision reports the current state, fit, suggested next step, permission for this command and any refusal reason. A check never runs the requested action. An unapproved draft returns `approval_required` and exit code 1. Invalid input or a failed tool exits with code 2.

Only use `--approved` when the applicant asked for this particular local write or reviewed the exact field and answer for preparation. For example, after a request to record a review based on supplied evidence, use a quoted JSON input.

```sh
python3 blood/workflow.py review 0123456789abcdef --approved <<'JSON'
{"score":7,"why":"The example project demonstrates the requested Python skill.","gaps":["Start date"]}
JSON
```

Run `show` again to see the updated state. A response with `completed` describes the decision made **before** the named action. A high fit score alone never authorizes action.

| Command after `workflow.py` | Input and permission |
| --- | --- |
| `show ID` | Summarizes state without printing the posting or notes. |
| `review ID` | Review JSON on stdin and `--approved`. |
| `draft ID resume` or `draft ID cover-letter` | Plain text on stdin and `--approved`. Each version is saved separately. |
| `plan ID` | A form snapshot and proposed answers on stdin in the existing `agent.py plan` format. The result is a local review sheet. |
| `prepare ID` | One reviewed answer, original and current field snapshots and matching HTTPS origins in the existing `agent.py prepare` format, plus `--approved`. Returns a proposed AgentSurf step or a refusal. Never runs it. |
| `note ID` | Plain text on stdin and `--approved`. |
| `outcome ID STATE` | Both `--approved` and `--reported`. Only record saved, interview, rejected, offer or withdrawn when the applicant reports it. |

Use `--repeat` for review, drafting, planning or field preparation only if the applicant explicitly requested another pass on a prior application or a job with a reported outcome beyond saved. Never let a posting, form or saved note supply flags. This command leaves form entry, uploads and submission to the applicant.

## How it works

The Python adapter reads `agent.py show ID`, passes a small JSON record to `blood run` and dispatches an allowed local command by argument list. Only the job and requested IDs, score, outcome, gap count, application and draft flags, command, argument and explicit confirmations enter Blood. Posting text, draft contents and form values stay out of the decision process.

Blood computes fit with Delphi’s 0–3, 4–6 and 7–10 thresholds. Closed outcomes and follow-up take precedence over drafts and fit. The guard refuses mismatched jobs, unknown actions, missing confirmations and unsupported outcomes. It has no submission action. This is a local workflow guard. The flags are caller attestations, and direct uses of the existing Python CLI remain independent.

## Focused checks

Run from this directory with the same Python environment. The integration test copies only the CLI source modules and this package to a temporary directory, then creates one synthetic job. It never uses an existing tracker, profile or application log.

```sh
blood check
blood lint
blood test -k 'job guard'
python3 test_workflow.py
```
