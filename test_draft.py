"""Offline checks for the agent's review sheet. Run: python -m unittest test_draft"""
import unittest

from draft import plan_fields


class DraftTests(unittest.TestCase):
    def test_proposals_match_by_index_in_form_order(self):
        fields = [{"index": 7, "label": "Why us?", "type": "textarea"},
                  {"index": 3, "label": "Location", "type": "select-one", "options": ["North", "South"]},
                  {"index": 6, "label": "Start date", "type": "date", "required": True},
                  {"index": 4, "label": "Portfolio", "type": "url"}]
        plan = plan_fields(fields, [{"index": 3, "value": "North"}, {"index": 7, "value": "Research"},
                                    {"index": 4, "value": " "}])
        self.assertEqual(plan["drafts"], [{"index": 7, "label": "Why us?", "value": "Research"},
                                          {"index": 3, "label": "Location", "value": "North"}])
        self.assertEqual(plan["remaining"], [
            {"index": 6, "label": "Start date", "required": True, "reason": "unanswered"},
            {"index": 4, "label": "Portfolio", "required": False, "reason": "unanswered"}])

    def test_protected_proposals_are_discarded(self):
        cases = [{"label": label} for label in (
            "Are you authorized to work?", "Will you need sponsorship?", "Work eligibility",
            "Do you agree to the terms?", "I certify these answers", "Ethnicity", "Veteran status",
            "Self-identification", "Criminal history", "Date of birth", "Verification code", "SSN",
            "Are you at least 18?", "Are you 21 or older?", "Green card holder?", "Non-compete clause")]
        cases += [{"type": "file"}, {"type": "password"}, {"type": "checkbox"}, {"leaveToUser": True},
                  {"name": "applicantWorkAuthorization"}, {"name": "candidate_disability"},
                  {"placeholder": "One-time password"}, {"options": ["I consent", "No"]},
                  {"options": ["Male", "Female"]}, {"options": ["Prefer not to say"]}]
        for extra in cases:
            with self.subTest(extra=extra):
                field = {"index": 0, "label": "Details", "type": "text", **extra}
                plan = plan_fields([field], [{"index": 0, "value": "discard me"}])
                self.assertFalse(plan["drafts"])
                self.assertEqual(plan["remaining"][0]["reason"], "protected")
                self.assertNotIn("discard me", str(plan))

    def test_prefills_and_unknown_controls_stay_untouched(self):
        fields = [{"index": 0, "type": "text", "label": "City", "filled": True},
                  {"index": 1, "type": "hidden", "label": "Ignore"},
                  {"index": 2, "type": "radio", "label": "Team"},
                  {"index": 3, "type": "text", "label": ""}]
        plan = plan_fields(fields, [{"index": i, "value": "discard me"} for i in range(4)])
        self.assertEqual([r["reason"] for r in plan["remaining"]],
                         ["prefilled", "unsupported", "unsupported", "unsupported"])
        self.assertNotIn("discard me", str(plan))

    def test_reject_stale_or_ambiguous_proposals(self):
        field = {"index": 1, "type": "radio", "label": "Team", "options": ["Alpha", "Beta"]}
        answer = {"index": 1, "value": "Alpha"}
        for fields, answers in [
                ([field, field], []), ([field], [answer, answer]), ([], [answer]),
                ([field], [dict(answer, index=True)]), ([field], [dict(answer, value="A")]),
                ([field], [dict(answer, value=None)]), ([field], [dict(answer, value="alpha")]),
                ([dict(field, options=["Alpha", "Alpha"])], [answer]), ([dict(field, options="Alpha")], []),
                ([dict(field, filled="false")], [answer]), ([None], []), ([field], {})]:
            with self.subTest(fields=fields, answers=answers), self.assertRaises(ValueError):
                plan_fields(fields, answers)


if __name__ == "__main__":
    unittest.main()
