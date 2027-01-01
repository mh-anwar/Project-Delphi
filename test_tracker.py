"""Offline review tracker checks. Run: python test_tracker.py"""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


class TrackerTests(unittest.TestCase):
    def setUp(self):
        # store opens its database at import time. Keep even that first open in the test directory.
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        with patch.dict(sys.modules, config=SimpleNamespace(ROOT=Path(directory.name))):
            sys.modules.pop("store", None)
            import store
        self.store = store
        self.addCleanup(lambda: store.DB.close())
        store.save_job({"id": "one"})
        store.save_job({"id": "two"})

    def test_verdict_thresholds(self):
        s = self.store
        self.assertIsNone(s.get_review("one")["verdict"])
        for score, verdict in [(0, "skip"), (3, "skip"), (4, "maybe"), (6, "maybe"), (7, "apply"), (10, "apply")]:
            s.save_review("one", score, "Python role", [])
            self.assertEqual(s.get_review("one")["verdict"], verdict)

    def test_review_preserves_notes_outcome_and_bot_state(self):
        s = self.store
        s.set_status("one", "shown")
        s.add_note("one", " First ")
        s.save_review("one", 5, "Check dates", ["Dates"])
        s.set_outcome("one", "interview")
        s.add_note("one", "Second")
        s.save_review("one", 8, "Dates match", ["Rust"])
        s.DB.close()
        s.DB = s.open_db(s.ROOT / "delphi.db")
        self.assertEqual(s.get_review("one"), dict(score=8, verdict="apply", why="Dates match", gaps=["Rust"],
                                                  notes=["First", "Second"], outcome="interview"))
        self.assertEqual(s.job_status("one"), "shown")
        self.assertFalse(s.APPLIED_CSV.exists())

    def test_latest_first_and_outcome_filter(self):
        s = self.store
        self.assertEqual(s.list_tracked(), [])
        s.add_note("one", "Follow up")
        s.set_outcome("two", "rejected")
        self.assertEqual(s.list_tracked(limit=1), [{"id": "two"}])
        s.add_note("one", "Updated")
        self.assertEqual(s.list_tracked(), [{"id": "one"}, {"id": "two"}])
        self.assertEqual(s.list_tracked(outcome="rejected"), [{"id": "two"}])

    def test_invalid_changes_leave_tracker_empty(self):
        s = self.store
        for score in (-1, 11, True, "3", 1.2):
            self.assertRaises(ValueError, s.save_review, "one", score, "Reason", [])
        for gaps in ("missing", [None], [" "], ["x" * 501], ["x"] * 21):
            self.assertRaises(ValueError, s.save_review, "one", 4, "Reason", gaps)
        for text in ("  ", "x" * 2001):
            self.assertRaises(ValueError, s.save_review, "one", 4, text, [])
            self.assertRaises(ValueError, s.add_note, "one", text)
        self.assertRaises(ValueError, s.set_outcome, "one", "submitted")
        self.assertRaises(ValueError, s.list_tracked, -1)
        self.assertRaises(ValueError, s.list_tracked, outcome="applied")
        self.assertRaises(ValueError, s.save_review, "unknown", 1, "Reason", [])
        self.assertRaises(ValueError, s.add_note, "unknown", "Note")
        self.assertRaises(ValueError, s.set_outcome, "unknown", "offer")
        self.assertEqual(s.list_tracked(), [])


if __name__ == "__main__":
    unittest.main()
