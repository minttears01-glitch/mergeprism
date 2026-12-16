# Case study · A green test run with a missing test

We ran MergePrism on two consecutive first-parent changes in
[more-itertools](https://github.com/more-itertools/more-itertools).
We selected a known revert to check whether comparing test identities
could detect a removal that exit codes alone would miss.

## Measured results

Python 3.12.14 and Git 2.56.1 on Linux. Each row was run twice in a fresh
snapshot. The target was SequenceViewTests, not the entire upstream suite.

| Changes applied to 4d6bc06 | Process exits | Passing tests per run | Missing |
| --- | --- | ---: | --- |
| None | 0, 0 | 6 | — |
| [#1388](https://github.com/more-itertools/more-itertools/pull/1388) | 0, 0 | 6 | — |
| [#1392](https://github.com/more-itertools/more-itertools/pull/1392) | 0, 0 | 5 | test_slicing_deque |
| Both in order | 0, 0 | 5 | test_slicing_deque |

The full replay matched the final tree
`03cc4fcbccdf2522ce43d2ec37ad9a5a37c471a6`.
The [upstream diff](https://github.com/more-itertools/more-itertools/commit/a6df84dc0cc1ba03a7e54f8e6c5a5450b1bfffe5)
shows the test being intentionally removed with the feature. A missing
test is a review signal. This example does not establish an upstream bug,
adoption or endorsement. We did not contact the maintainers.

## Reproduce

Install MergePrism 0.5.0 in a virtual environment. Use a disposable machine
without credentials and review the snapshots before executing third-party code.
The clone needs full history. The command exits 1 for the observed removal.

```sh
git clone https://github.com/more-itertools/more-itertools.git
cd more-itertools
mergeprism --repeat 2 --junit prism-tests.xml --history 4d6bc06fdad609c8b81c93351a486c190ee21a74 a6df84dc0cc1ba03a7e54f8e6c5a5450b1bfffe5 -- mergeprism-unittest tests.test_more.SequenceViewTests
```

## 日本語

公開履歴の既知の取り消しを対象に、特定のテストクラスを4通り、各2回実行しました。
8回とも終了値は0でしたが、取り消しを含む場合に限って6件から5件に減少しました。
これは意図的な削除の検出例です。上流プロジェクトの不具合や導入実績を意味しません。
