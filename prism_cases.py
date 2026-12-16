"""Case-level evidence from fresh JUnit XML. Never retain failure bodies or logs."""
from pathlib import Path
import xml.etree.ElementTree as ET


def report_path(root, name):
    path = Path(name)
    if path.anchor or not path.parts or ".." in path.parts:
        raise ValueError("Use a relative JUnit report path inside each snapshot")
    root = Path(root).resolve()
    dest = root / path
    if dest.resolve() != dest:
        raise ValueError("JUnit path must not contain symlinks")
    return dest


def read_cases(root, name):
    path = report_path(root, name)
    if not path.is_file():
        raise ValueError("No fresh JUnit report")
    limit = 16 * 1024 * 1024
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit or b"<!DOCTYPE" in raw or b"\x00" in raw:
        raise ValueError("Unsupported JUnit XML (16 MiB limit, no DTD or NUL)")
    doc = ET.fromstring(raw)
    for element in doc.iter():
        element.tag = element.tag.rsplit("}", 1)[-1]
    if doc.tag not in ("testsuite", "testsuites"):
        raise ValueError("Expected JUnit testsuite or testsuites")
    cases = {}
    for suite in doc.iter("testsuite"):
        for case in suite.findall("testcase"):
            test = case.get("name")
            if not test:
                raise ValueError("Unnamed JUnit test")
            key = (case.get("classname") or suite.get("name", ""), test)
            if key in cases:
                raise ValueError("Ambiguous duplicate test: " + display(key))
            tags = {child.tag for child in case}
            status = next((s for s in ("error", "failure", "skipped") if s in tags), "pass")
            if tags.intersection({"flakyFailure", "flakyError", "rerunFailure", "rerunError"}):
                status = "unstable"
            cases[key] = status
    if not cases:
        raise ValueError("No JUnit test cases")
    return cases


def display(key):
    return "::".join(filter(None, key))


def compare(samples, prior):
    """Prior maps are for all proper subsets, including unknown ones."""
    if not samples or not all(samples):
        return {}, [], "error"
    keys = set().union(*samples)
    for subset in prior:
        keys.update(k for k, v in subset.items() if v == "pass")
    observed, findings = {}, []
    for key in sorted(keys):
        runs = [sample.get(key, "missing") for sample in samples]
        outcome = runs[0] if len(set(runs)) == 1 else "unstable"
        observed[key] = outcome
        if outcome == "pass":
            continue
        previous = [subset.get(key) for subset in prior]
        if outcome == "skipped" and "pass" not in previous:
            continue
        # A new test can have a smaller effective baseline than the suite:
        # without a pass on every subset its attribution stays unconfirmed.
        findings.append(dict(test=display(key), outcome=outcome, runs=runs,
                             minimal=bool(previous) and outcome != "unstable"
                             and all(v == "pass" for v in previous)))
    if "unstable" in observed.values():
        status = "unstable"
    elif findings:
        status = "fail"
    elif "pass" not in observed.values():
        status = "error"
    else:
        status = "pass"
    return observed, findings, status
