"""Offline shortlist checks with synthetic sources and a disposable database."""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


class ShortlistTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        config = SimpleNamespace(ROOT=Path(directory.name), PROFILE={"resume_text": "Python"}, env={}.get)
        with patch.dict(sys.modules, config=config):
            for name in ("shortlist", "store", "sources"):
                sys.modules.pop(name, None)
            import shortlist
        self.discover, self.valid_url = shortlist.discover, shortlist.valid_url
        self.store, self.profile = shortlist.store, config.PROFILE
        self.addCleanup(self.store.DB.close)
        self.job = lambda i, title="Python Intern", **kw: shortlist.sources._job(
            "test", f"Company {i}", title, ["Toronto, ON"], f"https://example.org/{i}", posted=i, **kw)
        for name in ("github_repos", "jobspy_jobs", "canvas_jobs"):
            stub = patch.object(shortlist.sources, name, return_value=[])
            setattr(self, name, stub.start())
            self.addCleanup(stub.stop)

    def test_ranking_and_deduplication(self):
        direct, recent, other = self.job(1), self.job(2), self.job(3, "Design Intern")
        repost = dict(self.job(4), company="Company-1", url="https://linkedin.com/jobs/4")
        mirror = dict(self.job(5), url=direct["url"] + "/apply?src=mail", posted=0)
        self.github_repos.return_value = [other, direct, recent, repost, mirror]
        self.assertEqual(self.discover(2), [recent, direct])
        self.assertEqual(self.store.get_job(direct["id"]), direct)
        self.assertTrue(self.store.is_new(direct["id"]))
        self.assertIsNone(self.store.get_job(other["id"]))
        self.jobspy_jobs.assert_not_called()
        self.canvas_jobs.assert_not_called()

    def test_previous_roles_and_links(self):
        tracked, shown, applied = self.job(1), self.job(2), self.job(3)
        for j in (tracked, shown):
            self.store.save_job(j)
        self.store.add_note(tracked["id"], "Discuss")
        self.store.set_status(shown["id"], "shown")
        self.store.log_application(applied, "manual")
        self.github_repos.return_value = [tracked, shown, applied, dict(self.job(6), id=shown["id"]),
                                         dict(self.job(4), company="Company-1"),
                                         dict(self.job(5), url=applied["url"] + "?src=other")]
        with patch.object(self.store, "applied_rows", wraps=self.store.applied_rows) as rows:
            self.assertEqual(self.discover(), [])
            rows.assert_called_once()

    def test_reused_url_cannot_redirect_a_review(self):
        original, other = self.job(2), self.job(1)
        self.store.save_job(original)
        self.github_repos.return_value = [dict(original, title="Different Python Intern"), other]
        self.assertEqual(self.discover(1), [other])
        self.assertEqual(self.store.get_job(original["id"]), original)

    def test_filters_and_optional_source(self):
        self.store.set_setting("countries", ["canada"])
        self.store.set_setting("blocked", ["company 2"])
        self.profile.update(degree_level="Bachelor", terms=["Summer"])
        self.github_repos.return_value = [self.job(1, countries=["usa"]), self.job(2),
                                         self.job(3, degrees=["PhD"]), self.job(4, terms=["Winter"]),
                                         self.job(5, "Manager"), dict(self.job(6), url="file:///tmp")]
        self.jobspy_jobs.return_value = [self.job(7)]
        self.assertEqual(self.discover(include_jobspy=True), [self.job(7)])
        self.jobspy_jobs.assert_called_once_with(["canada"])
        self.canvas_jobs.assert_not_called()

    def test_validation_before_fetch(self):
        for limit in (False, 0, 101):
            with self.assertRaises(ValueError):
                self.discover(limit)
        self.github_repos.assert_not_called()
        for url in ("http://x", "https://x:443/path?a=b", "https://[::1]/"):
            self.assertTrue(self.valid_url(url))
        for url in (None, "//x", "https:///1", "https://x:70000/", "http://x:", "https://user@x",
                    "https://x/\n1", "https://x/\x01", "https://x y", "https://[x", "file:///photo"):
            self.assertFalse(self.valid_url(url))


if __name__ == "__main__":
    unittest.main()
