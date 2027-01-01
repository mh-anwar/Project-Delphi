"""Prepare one reviewed AgentSurf web step. No browser, credential or session access."""
import json
import re
from urllib.parse import urlsplit

from draft import plan_fields
from shortlist import valid_url

# Only simple, non-sensitive application controls. All other fields stay with the applicant.
OPERATIONS = {"text": "fill", "textarea": "fill", "select": "select", "select-one": "select"}
AUTH = re.compile(r"password|passcode|passphrase|authenticat|one.time|verification|security code|sign.in|log.in|"
                  r"\b(otp|mfa|2fa|code|login|username|pin|secret)\b", re.I)
PERSONAL_INFO = re.compile(r"\b(name|phone|mobile|e.?mail|address|contact|signature|social security)\b", re.I)


def prepare(data):
    """Return a single program for the agent to review and dispatch, or no program at all."""
    origin = data.get("origin")
    if not valid_url(origin) or origin != data.get("current_origin"):
        raise ValueError("Expected the same approved and current HTTPS origin")
    parts = urlsplit(origin)
    if parts.scheme != "https" or origin != f"https://{parts.netloc}":
        raise ValueError("Use only an HTTPS origin without a path, query or fragment")

    fields, current, answers = data.get("fields"), data.get("current"), data.get("answers")
    if not isinstance(answers, list) or len(answers) != 1:
        raise ValueError("Provide one reviewed answer at a time")
    plan = plan_fields(fields, answers)
    plan_fields(current, [])
    for field in fields + current:
        if "value" in field or "filled" not in field:
            raise ValueError("Pass only a filled flag for each field, never a page value")
        identity = " ".join(field.get(k, "") for k in ("name", "label", "placeholder"))
        if field["type"].lower() == "password" or AUTH.search(identity):
            raise ValueError("Stop at authentication. Do not send sign-in fields to Delphi")

    index = answers[0]["index"]
    before = next(f for f in fields if f["index"] == index)
    after = next((f for f in current if f["index"] == index), None)
    if after != before:
        raise ValueError("The control changed. Review the new application snapshot")
    if not plan["drafts"]:
        reason = next(f["reason"] for f in plan["remaining"] if f["index"] == index)
        return {"program": None, "reason": reason}

    op = OPERATIONS.get(before["type"])
    value = plan["drafts"][0]["value"]
    # No interpolation, control characters, step separators or stored-program handles.
    if (not op or (op == "fill" and before.get("options")) or not 1 <= index <= 2**31 - 1
            or PERSONAL_INFO.search(before["label"]) or not value.isprintable()
            or any(c in value for c in '"\\;{}') or len(value) > 2000):
        return {"program": None, "reason": "manual"}
    return {"program": f"{op}({index}, {json.dumps(value, ensure_ascii=False)})"}
