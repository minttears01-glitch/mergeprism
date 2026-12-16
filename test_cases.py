import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from demo import CLI, fixture
from prism_cases import compare, read_cases, report_path


class Evidence(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        fixture(self.root)

    def run_matrix(self, command, expected, *flags):
        result = subprocess.run([sys.executable, CLI, "--junit", "tests.xml",
            "--json", *flags, "workers", "batch", "--", sys.executable, "-c", command],
            cwd=self.root, capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, expected, result.stderr + result.stdout)
        return json.loads(result.stdout)

    def test_existing_failure_masks_new_failure(self):
        report = self.run_matrix("""
from pathlib import Path
pair = Path('workers').read_text() == Path('batch').read_text() == '2'
failure = '<failure>private detail</failure>' if pair else ''
Path('tests.xml').write_text('<testsuite name="cart"><testcase name="old"><error/>'
    '</testcase><testcase name="total">'+failure+'</testcase></testsuite>')
raise SystemExit(1)
""", 1, "--isolate", "2")
        row = report["rows"][-1]
        self.assertFalse(row["minimal"])
        self.assertEqual([f["test"] for f in row["findings"] if f["minimal"]], ["cart::total"])
        self.assertEqual(row["files"], ["batch", "workers"])
        self.assertEqual([t["recovered"] for t in row["experiments"]], [["cart::total"]]*2)
        self.assertTrue(all(t["status"] == "fail" for t in row["experiments"]))
        self.assertNotIn("private detail", json.dumps(report["rows"]))

    def test_green_exit_hides_coverage_loss(self):
        report = self.run_matrix("""
from pathlib import Path
pair = Path('workers').read_text() == Path('batch').read_text() == '2'
tests = ('<testcase name="price"><skipped/></testcase>' if pair else
         '<testcase name="tax"/><testcase name="price"/>')
Path('tests.xml').write_text('<testsuite><testcase name="alive"/>'+tests+'</testsuite>')
""", 1, "--plan")
        row = report["rows"][-1]
        self.assertEqual(row["runs"], ["pass"])
        self.assertEqual(row["status"], "fail")
        self.assertEqual([f["outcome"] for f in row["findings"]], ["skipped", "missing"])
        self.assertFalse(report["plans"])

    def test_report_missing(self):
        report = self.run_matrix("pass", 2)
        self.assertTrue(all(r["issues"] and r["status"] == "error" for r in report["rows"]))

    def test_flaky_despite_constant_status(self):
        key = ("suite", "login")
        _, findings, status = compare([{key: "error"}, {key: "failure"}], [{key:"pass"}])
        self.assertEqual(status, "unstable")
        self.assertFalse(findings[0]["minimal"])

    def test_no_attribution_without_complete_evidence(self):
        key = ("suite", "login")
        _, findings, _ = compare([{key:"failure"}], [{key:"pass"}, {}, {key:"pass"}])
        self.assertFalse(findings[0]["minimal"])

    def test_ambiguous_empty_and_unsafe_reports(self):
        for content in ('<testsuite/>', '<testsuite><testcase name="x"/><testcase name="x"/></testsuite>',
                        '<!DOCTYPE suite><testsuite><testcase name="x"/></testsuite>'):
            (self.root / "tests.xml").write_text(content)
            with self.assertRaises(ValueError):
                read_cases(self.root, "tests.xml")
        with self.assertRaises(ValueError):
            report_path(self.root, "../outside")

    def test_namespace(self):
        (self.root / "tests.xml").write_text('<testsuites xmlns="urn:test"><testsuite>'
            '<testcase name="x" classname="a"><failure/></testcase></testsuite></testsuites>')
        self.assertEqual(read_cases(self.root, "tests.xml"), {("a","x"): "failure"})

    def test_rollback_does_not_reward_test_removal(self):
        report = self.run_matrix("""
from pathlib import Path
enabled = Path("workers").read_text() == "2"
case = '<testcase name="new"><failure/></testcase>' if enabled else ''
Path('tests.xml').write_text('<testsuite><testcase name="keep"/>'+case+'</testsuite>')
""", 1, "--isolate", "1")
        trial = report["rows"][1]["experiments"][0]
        self.assertEqual(trial["status"], "fail")
        self.assertFalse(trial["recovered"])

    def test_case_flips_despite_zero_exits(self):
        marker = self.root / "toggle"
        report = self.run_matrix(f"""
from pathlib import Path
p = Path({str(marker)!r})
error = '<error/>' if p.exists() else ''
p.unlink() if p.exists() else p.touch()
Path('tests.xml').write_text('<testsuite><testcase name="x">'+error+'</testcase></testsuite>')
""", 2, "--repeat", "2")
        for row in report["rows"]:
            self.assertEqual(row["runs"], ["pass", "pass"])
            self.assertEqual(row["status"], "unstable")
            self.assertEqual(row["findings"][0]["runs"], ["pass", "error"])
