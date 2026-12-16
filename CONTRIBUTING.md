# Contributing to MergePrism

English and Japanese reports are welcome. For a verdict you disagree with,
open a bug report with a small synthetic history. Describe which changes
you selected, their order, the check and the matrix you expected. Redact
identifiers, paths and command arguments before sharing.

## Develop locally

Use Python 3.10+ and Git 2.43+. No application dependencies are required.
From the repository root, run these commands before opening a pull request.

```sh
python -m unittest -v
python demo.py
python -m prism_ui
```

For UI changes, check the three-change failure, a two-change pass, history replay,
keyboard selection, narrow screens and an offline HTML export. For engine changes,
add a regression test with a disposable repository. Preserve the user's worktree,
index and refs. Do not change a result from unknown to passing to silence an error.

Keep each PR focused. Include the reason, before and after behavior, tests run
and known limitations. Update the English and Japanese guides when changing flags
or verdicts. Contributions are licensed under Apache-2.0.

日本語の Issue・PR も歓迎します。実データの代わりに小さな再現例を添え、
実行環境、期待した結果、実際の結果を記載してください。

## Release files

With Python 3.11+, setuptools and wheel installed, run
`python tools/build_release.py v0.5.0` using the tag matching pyproject.toml.
The wheel, offline demo and SHA256SUMS are written under dist. Publishing a
GitHub release runs this build on its tag after the tests pass and attaches
the files to that release.
