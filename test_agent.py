"""Narrow command-line checks against a disposable, offline Delphi installation."""
import json
import os
import runpy
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch


class AgentTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        for module in ("agent", "config", "draft", "filters", "shortlist", "sources", "store", "surf"):
            shutil.copy(Path(__file__).with_name(module + ".py"), self.root)
        # Access would fail even if someone had set API keys on their development machine.
        (self.root / ".env").mkdir()
        self.posting = {"company": "Example", "title": "Tools Intern", "url": "https://jobs.example.org/7"}

    def cli(self, *args, data="", fails=False):
        proc = subprocess.run([sys.executable, "-B", "agent.py", *args], cwd=self.root, text=True,
                              input=data if isinstance(data, str) else json.dumps(data),
                              capture_output=True, timeout=10)
        self.assertEqual(proc.returncode, 2 if fails else 0, proc.stderr)
        if fails:
            self.assertFalse(proc.stdout)
            self.assertNotIn("Traceback", proc.stderr)
        else:
            return json.loads(proc.stdout)

    def test_repeat_link_preserves_review_and_application_history(self):
        job_id = self.cli("track", data=self.posting)["job"]["id"]
        self.cli("review", job_id, data={"score": 7, "why": "Tools experience", "gaps": ["Linux"]})
        self.cli("note", job_id, data="Follow up Monday")
        self.cli("outcome", job_id, "interview")
        result = self.cli("track", data=dict(self.posting, url=self.posting["url"] + "/apply?src=list",
                                             description="Build tools"))
        self.assertEqual(result["job"]["description"], "Build tools")
        self.assertEqual(result["review"], {"score": 7, "verdict": "apply", "why": "Tools experience",
                                            "gaps": ["Linux"], "notes": ["Follow up Monday"], "outcome": "interview"})
        self.assertEqual([j["id"] for j in self.cli("list", "--outcome", "interview")], [job_id])
        with closing(sqlite3.connect(self.root / "delphi.db")) as db:
            self.assertEqual(db.execute("select id, status from jobs").fetchall(), [(job_id, "new")])
        self.assertFalse((self.root / "applied.csv").exists())
        self.assertFalse((self.root / "delphi.db").stat().st_mode & 0o077)

    def test_drafts_are_private_versions(self):
        job_id = self.cli("track", data=self.posting)["job"]["id"]
        paths = [self.cli("draft", job_id, "resume", data=text)["draft"] for text in ("First", "Revision")]
        self.assertEqual(sorted(paths), self.cli("show", job_id)["drafts"])
        self.assertEqual([(self.root / path).read_text() for path in paths], ["First", "Revision"])
        for path in paths:
            self.assertFalse((self.root / path).stat().st_mode & 0o077)
        self.cli("draft", "../other", "resume", data="No job", fails=True)

    def test_existing_bot_db_and_dotenv(self):
        path = self.root / "delphi.db"
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
                create table jobs (id text primary key, data text, status text, seen_at text);
                insert into jobs values ('old', '{}', 'shown', '2026-06-01');
            """)
        original_mode = path.stat().st_mode
        self.assertEqual(self.cli("list"), [])
        self.assertEqual(path.stat().st_mode, original_mode)
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(db.execute("select status from jobs where id='old'").fetchone(), ("shown",))
        (self.root / ".env").rmdir()
        (self.root / ".env").write_text("DELPHI_TEST_VALUE=offline\nDELPHI_OVERRIDE=file\n")
        with patch.dict(os.environ, DELPHI_OVERRIDE="override"):
            os.environ.pop("DELPHI_TEST_VALUE", None)
            env = runpy.run_path(str(self.root / "config.py"))["env"]
            self.assertNotIn("DELPHI_TEST_VALUE", os.environ)
            self.assertEqual(env("DELPHI_TEST_VALUE"), "offline")
            self.assertEqual(env("DELPHI_OVERRIDE"), "override")

    def test_plan_drops_sensitive_answer(self):
        result = self.cli("plan", data={"fields": [{"index": 1, "type": "text", "label": "Visa status"}],
                                        "answers": [{"index": 1, "value": "omit"}]})
        self.assertEqual(result["drafts"], [])
        self.assertEqual(result["remaining"][0]["reason"], "protected")
        self.assertNotIn("omit", str(result))

    def surface(self, field, value):
        return {"origin": "https://jobs.example.org", "current_origin": "https://jobs.example.org",
                "fields": [field], "current": [field], "answers": [{"index": field["index"], "value": value}]}

    def test_prepare_single_step(self):
        field = {"type": "textarea", "index": 12, "label": "Why this role?", "filled": False}
        body = self.surface(field, "I'm interested in tools.")
        result = self.cli("prepare", data=body)
        self.assertEqual(result["program"], "fill(12, \"I'm interested in tools.\")")
        choice = dict(field, type="select-one", label="Team", options=["Tools", "Data"])
        self.assertEqual(self.cli("prepare", data=self.surface(choice, "Tools")), {"program": 'select(12, "Tools")'})

    def test_prepare_changed_page_or_control(self):
        field = {"type": "text", "index": 2, "label": "Team", "filled": False}
        body = self.surface(field, "Tools")
        for fresh in ([], [dict(field, label="Other")], [dict(field, filled=True)], [dict(field, value="")]):
            self.cli("prepare", data=dict(body, current=fresh), fails=True)
        self.cli("prepare", data=dict(body, current_origin="https://other.example.org"), fails=True)
        for origin in ("http://jobs.example.org", "https://jobs.example.org/path", "https://jobs.example.org?x"):
            self.cli("prepare", data=dict(body, origin=origin, current_origin=origin), fails=True)

    def test_prepare_refuses_authentication_and_program_syntax(self):
        field = {"type": "text", "index": 2, "label": "Team", "filled": False}
        body = self.surface(field, "Tools")
        for extra in ({"label": "Authenticator code"}, {"type": "password"}):
            self.cli("prepare", data=dict(body, current=[field, dict(field, index=3, **extra)]), fails=True)
        for text in ('a"; other()', "a\nb", "${base}", "x\\y"):
            self.assertIsNone(self.cli("prepare", data=self.surface(field, text))["program"])
        for extra in ({"type": "file"}, {"type": "checkbox"}, {"label": "Sponsorship"},
                      {"label": "Email address"}, {"filled": True}):
            self.assertIsNone(self.cli("prepare", data=self.surface(dict(field, **extra), "skip"))["program"])

    def test_bad_input_does_not_record_a_review(self):
        for data in ("{", [], {}, dict(self.posting, url="file:///tmp"), dict(self.posting, locations="ON")):
            self.cli("track", data=data, fails=True)
        self.assertEqual(self.cli("list"), [])
        job_id = self.cli("track", data=self.posting)["job"]["id"]
        self.cli("review", job_id, data={"score": True, "why": "No"}, fails=True)
        self.cli("outcome", job_id, "submitted", fails=True)
        self.cli("track", data=dict(self.posting, title="Other job"), fails=True)
        self.assertIsNone(self.cli("show", job_id)["review"]["score"])


if __name__ == "__main__":
    unittest.main()
