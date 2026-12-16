# MergePrism

[Website](https://minttears01-glitch.github.io/mergeprism/) · [Interactive demo](https://minttears01-glitch.github.io/mergeprism/demo.html) · [Real-world replay](https://minttears01-glitch.github.io/mergeprism/replay.html)

[日本語](README.ja.md) · [Apache-2.0](LICENSE) · Python 3.10+ · Git 2.43+ · Linux / Windows / macOS

**Which changes must land together to break a check?** Give MergePrism two to six
local Git tips and a command. It tests every subset, including the common base,
and marks a failure as minimal only when **every proper subset passed**. This can expose
multiple independent interactions even when the final merge passes.

![MergePrism showing a memory budget regression that only appears when three branches meet](docs/review.png)

## Try the demo

With Python 3.10+ and Git 2.43+ on your path, run the following commands.
On Windows you can use `py` in place of `python`.

```sh
git clone https://github.com/minttears01-glitch/mergeprism.git mergeprism
cd mergeprism
python -m prism_ui
```

Open the printed local URL. The demo uses a temporary Git repository.
Select the red node to inspect the failing test and the single-file retests.
Deselect one branch and click **Run checks**. All four remaining combinations
should pass. Stop the server with Ctrl+C.

**Use trusted changes only.** Tests run with your permissions.
Read [Security](SECURITY.md) before running checks on real projects.

## Python unittest

With MergePrism installed, run a named test class without adding a JUnit plugin.

```sh
mergeprism --junit prism-tests.xml branch-a branch-b -- mergeprism-unittest tests.test_cart.CartTests
```

Omit the class name to discover tests from the snapshot root. Subtests share
their parent test ID. A skipped subtest marks its parent skipped unless a more
severe outcome occurs. Expected failures count as skips and unexpected
successes count as failures. The runner refuses to overwrite a report.

[Case study: eight passing runs, one missing test](docs/replay.md)

## Case-level regressions and single-file experiments

The Web demo enables both features. For a trusted project with pytest installed:

```sh
mergeprism --junit results.xml --repeat 2 --isolate 8 branch-a branch-b -- python -m pytest --junitxml=results.xml
```

The same options work with mergeprism-web and mergeprism-desktop. Any runner
can write one fresh JUnit XML file per snapshot (relative path, at most 16 MiB,
no DTD or NUL). Use a stable suite without early stopping. Identity is class
(or suite if absent) plus test name. Renaming or filtering may look like removal.
Missing, empty, ambiguous or invalid reports are inconclusive. Review test and
file names before sharing. Failure bodies are not included in case findings.

A case that passed in **all** proper subsets but now fails, errors, disappears
or skips gets its own minimal regression marker, even when the suite was
already red. Process exit results are recorded separately. Changing test
outcomes across repetitions are unstable. No evidence means no attribution.

Optional `--isolate N` restores one changed path at a time to its base state
in a disposable index, up to N experiments total across minimal failures
(first 30 paths per candidate, repeat count applies). Recovered means the
individual test passed again. Restoring a test or its configuration can also
change results. These experiments are diagnostic, do not prove causation
and do not change the matrix exit code. No checkout edits are made.

## What the demo checks

Run `python3 demo.py` from this checkout. No runtime packages or network needed.
The demo creates three real branches in a temporary repository. Each doubles
one factor in a memory budget of 6 MiB.

| Changes | Peak MiB | Check |
| --- | ---: | --- |
| Base | 1 | pass |
| Workers, batch or payload alone | 2 | pass × 3 |
| Any pair | 4 | pass × 3 |
| Workers + batch + payload | 8 | **minimal failure** |

The demo exits 0 when it detects this exact pattern. The CLI itself exits 1
when it finds a failure. Try reducing the budget to 3 in a copy of the demo:
the three pairs become minimal failures.

## Three interfaces, one local engine

Install with `python -m pip install .` in a virtual environment. Use recent Git
(2.43+ recommended). History replay requires `git merge-tree --merge-base`.
All analysis runs locally without AI, an account or runtime Python packages.

Run `mergeprism-web` and open the printed loopback URL, or run
`mergeprism-desktop` for an isolated Chromium, Chrome or Edge app window.
No arguments starts a synthetic demo. From source use `python -m prism_ui`
or `python -m prism_ui --desktop`. For trusted local projects:

```sh
mergeprism-web --history v1 v2 workers batch payload -- python check.py
mergeprism-desktop workers batch payload -- python check.py
mergeprism --plan --html workers batch payload -- python check.py > universe.html
mergeprism --plan --history v1 v2 -- python check.py
```

- **Combination map** shows one node per subset. Columns count changes and
  edges add one change. Select a node or table row to inspect it. HTML exports
  are standalone interactive reports without the command or rerun controls.
- **Simulate** runs a selected subset matrix. Both live interfaces pin
  refs and the test command at launch. Restart to refresh. By default they run one check
  per snapshot with a 60-second timeout and enable planning. Stop Web with Ctrl+C.
- **Merge order** tries input order first, then permutations, spending up to
  24 extra ordered prefix checks. It reports up to three orders with a passing
  base, passing prefixes and the same final tree as the input sequence or release.
  No result does not rule out other orders. Results apply only to this check.
- **History** replays 2–6 consecutive first-parent changes after FROM
  through TO. Each commit including a merge is a delta against its first parent.
  Omitted dependencies can cause conflicts. Full replay must match TO's tree
  or the CLI exits 2. Historical dependencies and services are not recreated.
- The server binds only to loopback. Use a trusted machine. Other local users
  may be able to access reports or rerun checks. MergePrism does not upload
  source code. Checks, Git filters and browser software can still use the network.

## Review a release queue

Install with `python3 -m pip install .` in an activated virtual environment, or
invoke the absolute path to mergeprism.py with Python. From the repository
under review, using trusted local branches with a shared starting point:

```sh
mergeprism --repeat 2 --verbose workers batch payload -- python3 check.py
mergeprism --markdown workers batch payload -- python3 check.py > review.md
mergeprism --json workers batch payload -- python3 check.py > matrix.json
```

Replace the names and check with your own. The command runs directly without a
shell in each fresh snapshot. Use a stable check present on every branch, or
an absolute path to an external harness. Install dependencies ahead of time.
Return 0 for pass, 1 for an assertion failure, anything else for a check error.
Some runners also return 1 for setup errors. Inspect the failing output with
`--verbose` (last 2048 bytes per nonzero exit) before attributing a regression.

For a PR comment, include the Markdown table, check command, platform and
expected behavior. Review before sharing: JSON includes command arguments and
verbose output may contain sensitive data. Reproduce with the listed commit
IDs in the same order. There is no automatic posting or telemetry.

## Interpretation and limits

- Git computes one octopus merge base. Nonempty subsets start at their first
  tip and merge remaining tips left to right with `git merge-tree --write-tree`
  and temporary merge commits. Order matters. Shared history may confound
  attribution. Prefer independent branches forked from the same commit.
- Synthetic objects, index and snapshots live in temporary directories.
  No checkout switch or stash is required. Uncommitted edits are excluded.
  Checks requiring .git, submodules, Git LFS or project-specific checkout
  filters are outside the supported workflow.
- A conflicting prefix blocks its extensions. Other subsets are still tested.
  Mixed repeat outcomes are unstable. Timeouts default to 60 seconds per run
  (`--timeout SEC`). Incomplete evidence prevents a minimality claim for
  affected supersets. A failing base is itself a minimal failure.
- Exit 0 means all checks passed, 1 means failures with complete coverage,
  2 means incomplete coverage or a usage error. Inspect the report even on 2.
  Cost is 2^N × repeats, at most 64 snapshots per round.
- **Trusted code only.** Temporary directories provide no security boundary.
  Tests and Git filters have the caller's permissions, network and environment.
  Never run unreviewed PRs with credentials. Use a disposable sandbox for
  third-party work. Avoid checks that leave servers or shared state behind.

## Contribute

See [Contributing](CONTRIBUTING.md) and the [code of conduct](CODE_OF_CONDUCT.md).
Run `python3 -m unittest -v` and `python3 demo.py`. For a wrong verdict,
please provide a small synthetic history, Git/Python versions, the expected
matrix and a redacted actual matrix. For a real-world use report, describe
the release decision the result changed. Please omit private code and secrets.
