"""Exhaustively probe interactions between trusted Git tips."""
import argparse
from collections import Counter
import html
import itertools
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

from prism_cases import compare, display, read_cases, report_path


def git(repo, *args, allowed=(0,), env=None):
    result = subprocess.run(["git", "-C", repo, *args], capture_output=True,
                            text=True, errors="replace", env=env)
    if result.returncode not in allowed:
        raise ValueError(result.stderr.strip() or f"git {args[0]} failed")
    return result.stdout.strip(), result.returncode


def resolve(repo, name):
    return git(repo, "rev-parse", "--verify", "--end-of-options",
               name + "^{commit}")[0]


def combine(db, left, right, parent=None):
    options = ["--merge-base=" + parent] if parent else []
    output, code = git(db, "merge-tree", "--write-tree", *options, left, right,
                       allowed=(0, 1))
    if code:
        return None
    env = dict(os.environ, GIT_AUTHOR_NAME="MergePrism",
               GIT_AUTHOR_EMAIL="probe@example.invalid",
               GIT_COMMITTER_NAME="MergePrism",
               GIT_COMMITTER_EMAIL="probe@example.invalid")
    return git(db, "commit-tree", output.splitlines()[0], "-p", left,
               "-p", right, "-m", "Temporary probe", env=env)[0]


def probe(db, commit, command, timeout, verbose, junit):
    with tempfile.TemporaryDirectory() as work:
        (db / "probe-index").unlink(missing_ok=True)
        git(db, "--work-tree=" + work, "read-tree", "--reset", "-u", commit,
            env=dict(os.environ, GIT_INDEX_FILE=str(db / "probe-index")))
        if junit and report_path(work, junit).exists():
            return "error", {}, "JUnit path already exists in snapshot"
        with (tempfile.TemporaryFile() if verbose else open(os.devnull, "wb")) as log:
            proc = subprocess.Popen(command, cwd=work, stdin=subprocess.DEVNULL,
                                    stdout=log, stderr=subprocess.STDOUT,
                                    start_new_session=True)
            try:
                code = proc.wait(timeout)
            except (subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
                try:
                    if os.name == "nt":
                        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                                       capture_output=True)
                        proc.kill()
                    else:
                        os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait()
                if isinstance(exc, KeyboardInterrupt):
                    raise
                return "timeout", {}, "Timeout"
            if verbose and code:
                log.seek(max(0, log.tell() - 2048))
                print(log.read().decode(errors="replace"), file=sys.stderr)
            if code not in (0, 1):
                return "error", {}, f"Check exited {code}"
            cases = {}
            if junit:
                try:
                    cases = read_cases(work, junit)
                except (ET.ParseError, ValueError, OSError, LookupError) as exc:
                    return "error", {}, str(exc)
                if code and not set(cases.values()).intersection({"failure", "error", "unstable"}):
                    return "error", {}, "Nonzero exit without corresponding JUnit failure"
            return ("fail" if code else "pass"), cases, None


def changed_paths(db, base, commit):
    # NUL-separated raw paths preserve whitespace and avoid interpreting glob syntax.
    output = subprocess.check_output(["git", "-C", db, "diff", "--no-renames",
                                      "--name-only", "-z", base, commit])
    return [os.fsdecode(name) for name in output.split(b"\0") if name][:30]


def rollback(db, base, commit, path, args, command, expected, targets):
    """Restore just one path in a disposable index and retest the resulting tree."""
    env = dict(os.environ, GIT_INDEX_FILE=str(db / "experiment-index"))
    git(db, "read-tree", commit, env=env)
    git(db, "--literal-pathspecs", "--work-tree=" + str(db), "restore",
        "--staged", "--source=" + base, "--", path, env=env)
    tree = git(db, "write-tree", env=env)[0]
    if changed_paths(db, commit, tree) != [path]:
        return dict(path=path, tree=tree, status="inconclusive", recovered=[])
    results = [probe(db, tree, command, args.timeout, args.verbose, args.junit)
               for _ in range(args.repeat)]
    runs = [code for code, _, _ in results]
    status = runs[0] if len(set(runs)) == 1 else "unstable"
    recovered = []
    if args.junit and all(sample for _, sample, _ in results):
        samples = [sample for _, sample, _ in results]
        required = {key: "pass" for key, status_before in expected.items()
                    if status_before in ("pass", "failure", "error") or key in targets}
        observed, _, verdict = compare(samples, [required])
        if status == "pass" or verdict in ("unstable", "error"):
            status = verdict
        recovered = [display(k) for k in targets if observed.get(k) == "pass"]
    return dict(path=path, tree=tree, status=status, recovered=recovered)


def analyze(args, command, repo=None):
    repo = Path(repo or Path.cwd())
    if any(os.getenv(k) for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
                                  "GIT_OBJECT_DIRECTORY", "GIT_COMMON_DIR")):
        raise ValueError("Run outside Git hooks with Git path overrides unset")
    parents = {}
    if args.history:
        base, end = (resolve(repo, ref) for ref in args.history)
        chain = git(repo, "rev-list", "--first-parent", "--max-count=7",
                    end, "^" + base)[0].splitlines()[::-1]
        if not 2 <= len(chain) <= 6 or resolve(repo, chain[0]+"^1") != base:
            raise ValueError("Select 2–6 consecutive first-parent changes")
        tips = {f"{i+1}·{sha[:9]}": sha for i, sha in enumerate(chain)}
        parents = dict(zip(tips, [base] + chain[:-1]))
    else:
        tips = {name: resolve(repo, name) for name in args.refs}
        if len(set(tips.values())) != len(args.refs):
            raise ValueError("Supply distinct commits")
        bases = git(repo, "merge-base", "--all", "--octopus", *tips.values())[0].splitlines()
        if len(bases) != 1:
            raise ValueError("Expected one common merge base")
        base = bases[0]
    objects = git(repo, "rev-parse", "--path-format=absolute", "--git-path", "objects")[0]
    fmt = git(repo, "rev-parse", "--show-object-format")[0]
    rows, commits, plans = {}, {(): base}, []
    history = None
    junit = args.junit
    evidence = {}
    remaining = args.isolate
    with tempfile.TemporaryDirectory() as directory:
        db = Path(directory)
        git(db, "init", "--bare", "--quiet", "--object-format=" + fmt)
        (db / "objects/info/alternates").write_bytes(Path(objects).as_posix().encode() + b"\n")

        def evaluate(group):
            if group in rows:
                return rows[group]
            if group:
                prefix = commits[group[:-1]]
                last = group[-1]
                if not parents and len(group) == 1:
                    commits[group] = tips[last]
                else:
                    commits[group] = (combine(db, prefix, tips[last], parents.get(last))
                                      if prefix else None)
            commit = commits[group]
            runs, issues, findings = [], [], []
            evidence[group] = {}
            tree = None
            if commit:
                tree = git(db, "rev-parse", commit + "^{tree}")[0]
                if args.verbose:
                    print("Checking", group or "(base)", file=sys.stderr)
                samples = []
                for _ in range(args.repeat):
                    result, cases, issue = probe(db, commit, command, args.timeout,
                                                 args.verbose, junit)
                    runs.append(result)
                    samples.append(cases)
                    if issue and issue not in issues:
                        issues.append(issue)
                status = runs[0] if len(set(runs)) == 1 else "unstable"
                if junit and all(samples):
                    prior = [evidence.get(subset, {}) for size in range(len(group))
                             for subset in itertools.combinations(group, size)]
                    observed, findings, verdict = compare(samples, prior)
                    evidence[group] = observed
                    if verdict == "error":
                        issues.append("No active tests")
                    if status == "pass" or verdict in ("unstable", "error"):
                        status = verdict
            else:
                status = "conflict" if commits[group[:-1]] else "blocked"
            rows[group] = dict(refs=list(group), status=status, runs=runs,
                               tree=tree, minimal=False, issues=issues,
                               findings=findings, files=[], experiments=[],
                               counts=dict(Counter(evidence[group].values())))
            return rows[group]

        for size in range(len(tips) + 1):
            for group in itertools.combinations(tips, size):
                row = evaluate(group)
                row["minimal"] = row["status"] == "fail" and all(
                    other["status"] == "pass" for subset, other in rows.items()
                    if set(subset) < set(group))
                if group and (row["minimal"] or any(f["minimal"] for f in row["findings"])):
                    row["files"] = changed_paths(db, base, commits[group])
                    targets = [key for key, outcome in evidence[group].items()
                               if outcome in ("failure", "error", "missing", "skipped")
                               and all(values.get(key) == "pass"
                                       for sub, values in evidence.items()
                                       if set(sub) < set(group))]
                    for path in row["files"][:remaining]:
                        trial = rollback(db, base, commits[group], path, args, command,
                                         evidence[group], targets)
                        row["experiments"].append(trial)
                        remaining -= 1
        matrix = list(rows.values())
        target = rows[tuple(tips)]["tree"]
        if parents:
            actual = git(db, "rev-parse", end + "^{tree}")[0]
            history = dict(end=end, matched=actual == target, tree=actual)
            target = actual

        # Each ordered prefix has its own commit and test evidence. A passing
        # unordered subset does not prove the reversed order is safe.
        if args.plan and target and rows[()]["status"] == "pass":
            for order in itertools.permutations(tips):
                for length in range(1, len(order)+1):
                    prefix = order[:length]
                    if prefix not in rows and len(rows)-len(matrix) >= 24:
                        break
                    if evaluate(prefix)["status"] != "pass":
                        break
                else:
                    if rows[order]["tree"] == target:
                        plans.append(list(order))
                        if len(plans) == 3:
                            break
    return dict(junit=junit, base=base, tips=tips, command=command, rows=matrix,
                history=history, plans=plans, planning=args.plan,
                probes=list(rows.values())[len(matrix):])


def details(row):
    if row["counts"]:
        counts = ", ".join(f"{n} {k}" for k, n in row["counts"].items())
        yield "Test outcomes: " + counts
    yield from row["issues"]
    for item in row["findings"]:
        marker = " (minimal regression)" if item["minimal"] else ""
        yield f'{item["test"]}: {item["outcome"]}{marker}'
    for trial in row["experiments"]:
        recovered = ", ".join(trial["recovered"])
        suffix = f" (recovered: {recovered})" if recovered else ""
        yield f'Restore {trial["path"]}: {trial["status"]}{suffix}'
    if row["files"]:
        yield "Changed paths (up to 30): " + ", ".join(row["files"])


def markdown(report):
    """Use commit IDs and numeric labels to keep branch text out of Markdown."""
    labels = {name: str(i) for i, name in enumerate(report["tips"], 1)}
    lines = ["### MergePrism", "", f'Base `{report["base"]}`', ""]
    for name, sha in report["tips"].items():
        lines.append(f'- {labels[name]} = `{sha}`')
    lines.extend(["", "| Changes | Result | Minimal failure |",
                  "| --- | --- | --- |"])
    for row in report["rows"]:
        changes = " + ".join(labels[name] for name in row["refs"]) or "Base"
        result = row["status"]
        flag = "Yes" if row["minimal"] else ""
        lines.append(f"| {changes} | {result} | {flag} |")
    for row in report["rows"]:
        changes = " + ".join(labels[name] for name in row["refs"]) or "Base"
        for line in details(row):
            safe = html.escape(line).replace(chr(96), "&#96;")
            lines.append(f"\n- {changes} · <code>{safe}</code>")
    if report["history"]:
        lines.append(f'\nRelease tree matched: {report["history"]["matched"]}')
    if report["planning"]:
        lines.append("\nVerified orders: " + ("; ".join(
            " → ".join(labels[n] for n in plan) for plan in report["plans"]) or "none found"))
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__,
        usage="%(prog)s [--json | --markdown | --html] [--plan] [--isolate N] [--junit FILE] [--verbose] [--repeat N] [--timeout SEC] (REF REF ... | --history FROM TO) -- COMMAND ...")
    parser.add_argument("--isolate", type=int, default=0, metavar="N",
                        help="Try restoring up to N changed paths across minimal failures")
    parser.add_argument("--junit", metavar="FILE", help="Compare fresh per-snapshot JUnit XML")
    parser.add_argument("--verbose", action="store_true")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--markdown", action="store_true")
    output.add_argument("--json", action="store_true")
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--timeout", type=float, default=60)
    parser.add_argument("--history", nargs=2, metavar=("FROM", "TO"))
    parser.add_argument("--plan", action="store_true")
    output.add_argument("--html", action="store_true")
    parser.add_argument("refs", nargs="*")
    argv = sys.argv[1:]
    if "--" not in argv:
        if "--help" in argv or "-h" in argv:
            parser.print_help()
            return 0
        parser.error("Separate the check with --")
    i = argv.index("--")
    args, command = parser.parse_args(argv[:i]), argv[i+1:]
    if not command or (bool(args.refs) if args.history else not 2 <= len(args.refs) <= 6):
        parser.error("Provide 2–6 refs and a check command")
    if args.isolate < 0:
        parser.error("Isolation budget must be nonnegative")
    if args.repeat < 1 or not 0 < args.timeout < math.inf:
        parser.error("Repeat and timeout must be positive and finite")
    try:
        report = analyze(args, command)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    rows = report["rows"]
    if args.html:
        from prism_ui import page
        sys.stdout.buffer.write(page(report).encode("utf-8"))
    elif args.markdown:
        print(markdown(report))
    elif args.json:
        print(json.dumps(report, indent=2))
    else:
        print("Base", report["base"][:12])
        for row in rows:
            label = " + ".join(row["refs"]) or "(base)"
            marker = "  <-- minimal failure" if row["minimal"] else ""
            print(f'{row["status"]:10} {label}{marker}')
            for line in details(row):
                print("    " + line)
        if args.history:
            print("Release tree matched:", report["history"]["matched"])
        if args.plan:
            print("Verified orders:", report["plans"] or "none found")
    if report["history"] and not report["history"]["matched"]:
        return 2
    if any(row["status"] not in ("pass", "fail") for row in rows + report["probes"]):
        return 2
    return int(any(row["status"] == "fail" for row in rows + report["probes"]))


if __name__ == "__main__":
    sys.exit(main())
