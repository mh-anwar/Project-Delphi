"""Turn a form snapshot and proposed answers into a review sheet. No page or profile access."""
import re


TEXT = {"text", "textarea", "email", "tel", "url", "number", "date", "datepart", "month"}
CHOICE = {"select", "select-one", "listbox", "combobox", "radio", "yesno"}
# Check names and option text too. A generic label can hide an agreement or a demographic question.
PERSONAL = re.compile(
    r"\b(agree|consent|acknowledg|certif|attest|confirm|accept|understand|terms|privacy|signature|sign here|"
    r"permission|opt in|subscribe|marketing|legal|authori[sz]|sponsor|visa|citizen|immigra|work permit|"
    r"right to work|eligib\w* to work|work (eligib|auth|status)|allowed to work|permanent resident|"
    r"green card|h 1b|h1b|e verify|i 9\b|clearance|criminal|convict|background check|felony|sanction|"
    r"export control|non compete|conflict of interest|binding|arbitration|"
    r"eeo|equal opportunity|self identif|demographic|gender|sex|pronoun|race|racial|ethnic|nationality|"
    r"male\b|female\b|non ?binary|prefer not to|decline to|veteran|military|disab|accommodation|religio|"
    r"marital|indigenous|lgbt|birth|dob\b|age\b|years old|(?:over|at least) (?:16|18|21)\b|\d+ or older|"
    r"password|passcode|passphrase|authenticat|mfa\b|2fa\b|sign in|log in|login|pin\b|credential|"
    r"verification code|one time|otp\b|security question|ssn|sin\b|social security|"
    r"social insurance|passport|tax id|upload|attach)", re.I)


def _indexed(rows):
    if not isinstance(rows, list):
        raise ValueError("Expected a list of indexed entries")
    result = {}
    for row in rows:
        index = row.get("index") if isinstance(row, dict) else None
        if type(index) is not int or index < 0 or index in result:
            raise ValueError("Each entry needs a unique nonnegative integer index")
        result[index] = row
    return result


def _hold(field, options):
    if field.get("filled") or field.get("value") not in (None, ""):
        return "prefilled"
    kind = field["type"].lower()
    if kind in {"file", "password", "checkbox"} or field.get("leaveToUser"):
        return "protected"
    if kind not in TEXT | CHOICE or not field["label"].strip() or (kind in CHOICE and not options):
        return "unsupported"
    parts = [field["label"], field.get("name", ""), field.get("placeholder", ""), *options]
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", " ".join(parts))
    if PERSONAL.search(re.sub(r"[\W_]+", " ", text)):
        return "protected"
    return None


def plan_fields(fields, answers):
    """Match proposals by snapshot index. Held answers stay out of the result.

    English keyword checks are a backstop. Mark any other sensitive field with leaveToUser.
    """
    fields, answers = _indexed(fields), _indexed(answers)
    if answers.keys() - fields.keys():
        raise ValueError("Answer index missing from this snapshot")
    drafts, remaining = [], []
    for index, field in fields.items():
        options = field.get("options", [])
        if (not isinstance(field.get("label"), str) or not isinstance(field.get("type"), str)
                or not isinstance(field.get("name", ""), str) or not isinstance(field.get("placeholder", ""), str)
                or not isinstance(field.get("required", False), bool) or not isinstance(field.get("filled", False), bool)
                or not isinstance(options, list) or not all(isinstance(o, str) for o in options)):
            raise ValueError(f"Invalid field at index {index}")
        entry = {"index": index, "label": field["label"]}
        reason = _hold(field, options)
        value = answers[index].get("value") if index in answers else ""
        if not isinstance(value, str):
            raise ValueError(f"Expected a text answer at index {index}")
        if reason or not value.strip():
            remaining.append(dict(entry, reason=reason or "unanswered", required=field.get("required", False)))
        elif options and options.count(value) != 1:
            raise ValueError(f"Expected one matching option at index {index}")
        else:
            drafts.append(dict(entry, value=value))
    return {"drafts": drafts, "remaining": remaining}
