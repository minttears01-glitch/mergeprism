import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from demo import CLI, fixture, git


class Matrix(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.refs = fixture(self.root)

    def check(self, code, expected, *options):
        result = subprocess.run([sys.executable, CLI, "--json", *options,
            *self.refs, "--", sys.executable, "-c", code], cwd=self.root,
            capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, expected, result.stderr + result.stdout)
        return json.loads(result.stdout)["rows"]

    def test_triple_and_dirty_checkout(self):
        (self.root / "batch").write_text("99")
        git(self.root, "add", "batch")
        (self.root / "workers").write_text("100")
        before = git(self.root, "status", "--porcelain")
        rows = self.check("exec(open('check.py').read())", 1, "--repeat", "2")
        self.assertEqual([r["runs"] for r in rows], [["pass"]*2]*7 + [["fail"]*2])
        self.assertEqual([r["refs"] for r in rows if r["minimal"]], [self.refs])
        self.assertEqual(before, git(self.root, "status", "--porcelain"))
        self.assertEqual(git(self.root, "show", ":batch"), "99")
        self.assertEqual((self.root / "workers").read_text(), "100")

    def test_non_monotonic(self):
        rows = self.check("import sys; sys.exit(int(sum(int(open(n).read()) for n "
                          "in ['batch','payload','workers']) == 5))", 1)
        self.assertEqual(sum(r["minimal"] for r in rows), 3)
        self.assertEqual(rows[-1]["status"], "pass")

    def test_conflict(self):
        git(self.root, "checkout", "-qb", "other")
        (self.root / "workers").write_text("3")
        git(self.root, "commit", "-qam", "Triple workers")
        self.refs[1] = "other"
        rows = self.check("pass", 2)
        self.assertEqual(rows[4]["status"], "conflict")
        self.assertEqual(rows[-1]["status"], "blocked")
        self.assertFalse(any(r["minimal"] for r in rows))

    def test_unknown_subset(self):
        self.refs.pop()
        rows = self.check("import sys; sys.exit(2 if open('batch').read()=='1' else 1)", 2)
        self.assertFalse(any(r["minimal"] for r in rows))

    def test_timeout(self):
        self.refs.pop()
        rows = self.check("import time; time.sleep(10)", 2, "--timeout", "0.1")
        self.assertEqual({r["status"] for r in rows}, {"timeout"})

    def test_pass(self):
        self.assertEqual(len(self.check("pass", 0)), 8)

    def test_review_table(self):
        result = subprocess.run([sys.executable, CLI, "--markdown", *self.refs,
            "--", sys.executable, "check.py"], cwd=self.root, capture_output=True,
            text=True, timeout=30)
        self.assertEqual(result.returncode, 1)
        self.assertIn("| 1 + 2 + 3 | fail | Yes |", result.stdout)
        self.assertIn(git(self.root, "rev-parse", "batch"), result.stdout)

    def test_unstable(self):
        self.refs.pop()
        marker = self.root / "toggle"
        rows = self.check(f"from pathlib import Path; p=Path({str(marker)!r}); "
                          "old=p.exists(); p.unlink() if old else p.touch(); "
                          "exit(int(old))", 2, "--repeat", "2")
        self.assertEqual({r["status"] for r in rows}, {"unstable"})

    def test_help(self):
        output = subprocess.check_output([sys.executable, CLI, "--help"], text=True)
        self.assertIn("--markdown", output)

    def test_plan_skips_failing_prefix(self):
        code = ("import sys; sys.exit(int(open('workers').read()=='2' and "
                "open('batch').read()=='1'))")
        run = subprocess.run([sys.executable, CLI, "--json", "--plan",
            "workers", "batch", "--", sys.executable, "-c", code],
            capture_output=True, cwd=self.root, text=True, timeout=30)
        self.assertEqual(run.returncode, 1, run.stderr)
        report = json.loads(run.stdout)
        self.assertEqual(report["plans"], [["batch", "workers"]])
        self.assertEqual(report["rows"][-1]["tree"], report["probes"][0]["tree"])
        self.assertEqual(report["probes"][0]["status"], "pass")

    def test_history(self):
        git(self.root, "tag", "before")
        for name in self.refs:
            git(self.root, "merge", "--no-ff", "-qm", name, name)
        git(self.root, "tag", "after")
        run = subprocess.run([sys.executable, CLI, "--json", "--history", "before",
            "after", "--", sys.executable, "check.py"], cwd=self.root,
            capture_output=True, text=True, timeout=30)
        self.assertEqual(run.returncode, 1, run.stderr)
        report = json.loads(run.stdout)
        self.assertTrue(report["history"]["matched"])
        self.assertTrue(report["rows"][-1]["minimal"])
        self.assertEqual(report["rows"][-1]["tree"], git(self.root, "rev-parse", "after^{tree}"))

    def test_local_interface(self):
        import http.client
        import threading
        from prism_ui import server
        with server(self.root, self.refs, None, [sys.executable, "check.py"]) as httpd:
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            try:
                host = f"127.0.0.1:{httpd.server_port}"
                client = http.client.HTTPConnection(host, timeout=30)
                client.request("GET", "/")
                page = client.getresponse().read().decode()
                boot = json.JSONDecoder().raw_decode(page.split("const {config,report}=", 1)[1])[0]
                headers = {"X-Prism": boot["config"]["key"], "Origin": "http://"+host}
                for names, auth, expected in [
                        (self.refs, {}, 403), (["HEAD", "batch"], headers, 400),
                        (self.refs, headers, 200)]:
                    client.request("POST", "/run", json.dumps(names), auth)
                    response = client.getresponse()
                    body = response.read()
                    self.assertEqual(response.status, expected)
                report = json.loads(body)
                self.assertNotIn("command", report)
                self.assertTrue(report["rows"][-1]["minimal"])
                self.assertEqual(report["plans"], [])
                client.close()
            finally:
                httpd.shutdown()

    def test_offline_report(self):
        from prism_ui import page
        html = page(dict(command=["secret"], refs=["</script><script>alert(1)"]))
        self.assertNotIn("secret", html)
        self.assertNotIn("</script><script>", html)
