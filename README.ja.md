# MergePrism

[公式サイト](https://minttears01-glitch.github.io/mergeprism/?lang=ja) ・ [操作デモ](https://minttears01-glitch.github.io/mergeprism/demo.html) ・ [実測レポート](https://minttears01-glitch.github.io/mergeprism/replay.html)

複数の PR を同時に取り込むと、どの組み合わせでテストが壊れるかを調べます。
2〜6 本の Git ブランチについて、共通祖先を含む全組み合わせを検証します。
失敗した組み合わせのうち、そこから変更を1本以上取り除いた全パターンが成功したものに
「minimal failure」と表示します。

[English](README.md) ・ [貢献方法](CONTRIBUTING.md) ・ [セキュリティ](SECURITY.md) ・ [Apache 2.0](LICENSE)

![3件を同時に取り込んだ場合にだけ、メモリ予算を超えるデモ](docs/review.png)

## 最初のレビュー

Python 3.10 以上と Git 2.43 以上を推奨します。次のコマンドで一時リポジトリを使ったデモを起動します。
Windows で Python のコマンドが py の場合は python を py に置き換えてください。

```sh
git clone https://github.com/minttears01-glitch/mergeprism.git mergeprism
cd mergeprism
python -m prism_ui
```

表示されたローカル URL を開きます。3件すべてを含む赤い点を選ぶと、失敗したテストと、
ファイルを1つずつ戻した結果を確認できます。チェックを1つ外して **Run checks** を押すと
4通りすべてが成功します。終了は Ctrl+C です。

実際のコードを調べるときは、信頼できる変更とコマンドを使ってください。
一時フォルダーでの実行にもユーザーの権限があります。

## Python 標準の unittest で比較する

MergePrism のインストール後、ブランチと対象のテストクラスを指定します。

```sh
mergeprism --junit prism-tests.xml branch-a branch-b -- mergeprism-unittest tests.test_cart.CartTests
```

クラス名を省略するとルートから自動検出します。サブテストは親単位で集計し、
失敗やエラーがなければ一部のスキップも親のスキップとして記録します。
想定内の失敗はスキップ、予期しない成功は失敗扱いです。

[実測例：8回すべて成功しても検出できたテストの消失](docs/replay.md)

## v0.3 の詳細分析

Web デモは JUnit のテスト比較と、1ファイルずつ戻す実験を自動実行します。
実プロジェクトでは、対象の仮想環境に pytest が入っている場合、次のように使います。
ブランチ名は手元の参照に置き換えてください。

```sh
mergeprism --junit results.xml --repeat 2 --isolate 8 branch-a branch-b -- python -m pytest --junitxml=results.xml
```

同じ引数を mergeprism-web または mergeprism-desktop に渡せます。
各スナップショット内に新しく生成される JUnit XML を1つ指定してください。
テスト名とクラス名（なければスイート名）が識別子です。改名や実行対象の絞り込みも
消失として扱われるため、同じ条件で全件を実行してください。途中打ち切りは避けてください。

- 全体が失敗済みでも、個別テストがすべての部分集合で成功していれば、初めて失敗、
  エラー、スキップ、消失した最小の組み合わせを表示します。新設テストなど、
  以前の成功を確認できない場合は最小と断定しません。
- 終了値が常に0でも、テスト結果の揺れは unstable です。空・欠落・重複・不正な
  レポートや全件スキップは判定不能です。XML は16 MiB以下、DTD・NULなしに限ります。
  同じテストでも、別の組み合わせでの結果は個別に表示します。
- `--isolate 8` は最小の失敗ごとに変更パスを先頭30件まで候補にし、全体で最大8回、
  一時インデックス上で1件だけベースに戻して再実行します。各実験にも repeat を適用します。
  recovered は該当テストが再び成功したことを示します。テスト自体の変更や実行環境も
  結果に影響します。原因の断定や自動修正はしません。追加実験は終了値を変更しません。
- 実際のテストが何を検証するかはプロジェクト側で決まります。共有前にテスト名、
  ファイル名、JSON のコマンド引数を確認してください。

## まず試す

Python 3.10 以上、Git 2.43 以上で、リポジトリ直下から実行します。

```sh
python3 demo.py
python3 -m unittest -v
```

デモは一時リポジトリに3本のブランチを作ります。ワーカー数、バッチサイズ、
データ量をそれぞれ2倍にすると、必要なメモリは単独で2 MiB、2本なら4 MiB、
3本で8 MiBです。予算6 MiBを超える最後の1通りだけを検出すればデモ成功です。

## Web 版・デスクトップ版・CLI 版

Python 3.10 以上と Git 2.43 以上を推奨します。履歴再現には
`git merge-tree --merge-base` 対応版が必要です。仮想環境で
`python -m pip install .` を実行します。追加の Python 実行時依存はありません。

- `mergeprism-web` でデモを起動し、表示されたローカル URL をブラウザで開きます。
  終了は Ctrl+C です。
- `mergeprism-desktop` は Chromium、Chrome または Edge のアプリモードで
  同じデモを専用ウィンドウに表示します。独立したブラウザプロファイルを使います。
- インストール前でもリポジトリ直下で `python -m prism_ui` または
  `python -m prism_ui --desktop` を実行できます。

実際のリポジトリでは、信頼できるローカル参照とテストコマンドを起動時に指定します。
例のブランチ、タグ、テストは対象プロジェクトに合わせてください。

```sh
mergeprism-web --history v1 v2 workers batch payload -- python check.py
mergeprism-desktop workers batch payload -- python check.py
mergeprism --plan --html workers batch payload -- python check.py > universe.html
mergeprism --plan --history v1 v2 -- python check.py
```

**Combination map** の各点は変更の組み合わせです。左端が共通祖先で、右へ進むほど
変更が多く、線は変更を1つ追加する関係を示します。点や表の行を選ぶと詳細を確認できます。
HTML 出力はオフラインで操作できる結果ビューです。再実行にはライブ版を使います。

**Simulate** は選んだ変更を一時的な Git オブジェクトとして統合します。
起動時に参照先を固定するので、更新後は再起動してください。Web 版とデスクトップ版では
1回につき60秒でタイムアウトし、既定では各組み合わせを1回ずつ検証します。

**Merge order** はベースと全ての途中段階が成功し、最終ツリーが目標と一致する
順序を最大3件表示します。通常の全組み合わせに加えて最大24通りの順序付きの途中段階を
検証します。候補がなくても他の順序の成功を否定できません。テスト範囲外の安全性は保証しません。

**History** は開始点を含めず終了点を含む、第一親に沿った連続2〜6コミットを扱います。
マージコミットは第一親との差分1つとして扱います。省いた変更に依存する差分は競合する場合があります。
リリース全体の復元は Git ツリー ID で照合します。依存環境や当時のサービスは復元しません。
長い履歴では対象区間を絞ってください。

**Local First / AI Optional** — 全機能がローカルで動き、AI、外部 API、アカウントは不要です。
サーバーはループバックに限定し、ブラウザから新しいコマンドや任意の参照を指定できません。
ただしチェック自体や Git フィルターの通信を遮断する仕組みはありません。
共有マシン上の他ユーザーにも注意し、信頼できるコードだけを実行してください。

## リリース前のレビュー

仮想環境で `python3 -m pip install .` を実行し、検証対象のリポジトリに移動します。
同じコミットから分岐した信頼できるブランチと、どの版でも実行できるテストを指定します。

```sh
mergeprism --repeat 2 --verbose workers batch payload -- python3 check.py
mergeprism --markdown workers batch payload -- python3 check.py > review.md
```

レビュー時は表にテストコマンド、環境、期待する挙動を添えてください。
表には再現用のコミット ID が載ります。自動投稿はしません。

- 検証コマンドの終了値は 0 が成功、1 が失敗、それ以外が実行エラーです。
  環境不備でも 1 を返すテストがあるので、失敗ログも確認してください。
- ツールの終了値は 0 が全成功、1 が失敗あり、2 が判定不完全または引数エラーです。
  競合、タイムアウト、再試行での結果の不一致は原因の断定を避けます。
- 指定順にマージします。順序が変わると結果も変わり得ます。
  未コミットの変更は検証に含みません。検証先には .git がありません。
- 一時ディレクトリは安全な隔離環境ではありません。テストには実行者の権限があり、
  環境変数にもアクセスできます。未確認の PR を認証情報のある環境で実行しないでください。

詳細は [英語版](README.md) を参照してください。不具合の報告には、機密情報を除いた
再現手順と期待する判定を添えてください。
