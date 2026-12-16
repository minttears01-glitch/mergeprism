"""Run trusted unittest targets and emit per-test outcomes for MergePrism."""
import argparse
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET


class CaseResults(unittest.TextTestResult):
    """Group subtests by parent; preserve skips and expected failures."""

    severity = ("pass", "skipped", "failure", "error")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.records = []
        self.current = None
        self.outcome = None

    def startTest(self, test):
        super().startTest(test)
        self.current = test
        self.outcome = "pass"

    def mark(self, test, status):
        if self.current is None:
            # Fixture errors can occur before startTest or after stopTest.
            self.records.append((test.id(), status))
        elif self.severity.index(status) > self.severity.index(self.outcome):
            self.outcome = status

    def addFailure(self, test, err):
        self.mark(test, "failure")
        super().addFailure(test, err)

    def addError(self, test, err):
        self.mark(test, "error")
        super().addError(test, err)

    def addSkip(self, test, reason):
        self.mark(test, "skipped")
        super().addSkip(test, reason)

    def addExpectedFailure(self, test, err):
        self.mark(test, "skipped")
        super().addExpectedFailure(test, err)

    def addUnexpectedSuccess(self, test):
        self.mark(test, "failure")
        super().addUnexpectedSuccess(test)

    def addSubTest(self, test, subtest, err):
        if err is not None:
            self.mark(test, "failure" if issubclass(err[0], test.failureException) else "error")
        super().addSubTest(test, subtest, err)

    def stopTest(self, test):
        self.records.append((test.id(), self.outcome))
        self.current = None
        super().stopTest(test)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("targets", nargs="*", help="Dotted unittest names, or discover from cwd")
    parser.add_argument("--output", default="prism-tests.xml")
    args = parser.parse_args()
    path = Path(args.output)
    if path.exists():
        parser.error("Choose a fresh output file")
    sys.path.insert(0, str(Path.cwd()))
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromNames(args.targets) if args.targets else loader.discover(".")
    result = unittest.TextTestRunner(resultclass=CaseResults).run(suite)
    if loader.errors or not result.records:
        return 2
    root = ET.Element("testsuite", name="unittest")
    for identity, status in result.records:
        cls, _, name = identity.rpartition(".")
        case = ET.SubElement(root, "testcase", classname=cls, name=name)
        if status != "pass":
            ET.SubElement(case, status)
    with path.open("xb") as dest:
        ET.ElementTree(root).write(dest, encoding="utf-8", xml_declaration=True)
    return int(not result.wasSuccessful())


if __name__ == "__main__":
    sys.exit(main())
