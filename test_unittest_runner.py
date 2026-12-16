from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from prism_cases import read_cases


class RunnerTests(unittest.TestCase):
    def run_suite(self, body, code, *args):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            (path / "test_example.py").write_text("import unittest\n" + body)
            cmd = Path(__file__).with_name("prism_unittest.py").resolve()
            proc = subprocess.run([sys.executable, cmd, *args], cwd=path,
                                  capture_output=True, text=True, timeout=15)
            self.assertEqual(proc.returncode, code, proc.stderr)
            if code == 2:
                self.assertFalse((path / "prism-tests.xml").exists())
                return
            report = (path / "prism-tests.xml").read_text()
            self.assertNotIn("private detail", report)
            return {k[1]: v for k, v in read_cases(path, "prism-tests.xml").items()}

    def test_mixed(self):
        cases = self.run_suite("""
class Example(unittest.TestCase):
    def test_ok(self): pass
    def test_sub(self):
        with self.subTest(i=0): self.fail("private detail")
        with self.subTest(i=1): pass
    def test_bad(self): raise ValueError("private detail")
    @unittest.skip("private detail")
    def test_skip(self): pass
    @unittest.expectedFailure
    def test_known(self): self.fail()
    @unittest.expectedFailure
    def test_surprise(self): pass
""", 1)
        self.assertEqual(cases, dict(test_ok="pass", test_sub="failure",
            test_bad="error", test_skip="skipped", test_known="skipped",
            test_surprise="failure"))

    def test_select(self):
        self.assertEqual(self.run_suite("""
class Example(unittest.TestCase):
    def test_ok(self): pass
    def test_bad(self): self.fail()
""", 0, "test_example.Example.test_ok"), {"test_ok": "pass"})

    def test_empty(self):
        self.run_suite("", 2)

    def test_import_error(self):
        self.run_suite("raise ImportError('private detail')", 2)
