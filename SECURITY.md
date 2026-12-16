# Security

The current source on main is the maintenance target. Use the latest available
release and review changes before running them.

## Trust boundary

MergePrism invokes a command you supply against multiple local Git trees.
Temporary snapshots protect checkout state, but processes inherit permissions,
environment variables and network access. Only run reviewed commits, tests
and Git filters. For other code, use a disposable environment without credentials.
Never run a contributor's command in a privileged CI context.

The server listens on loopback. Keep it on a trusted machine and do not forward
it to a public interface. Anyone able to access it locally may be able to rerun
the configured test. Reports may include private test names, paths, commit IDs
and command arguments. Review them before sharing.

## Reporting a problem

Use **Security → Report a vulnerability** if available. Otherwise open a public
issue requesting a private contact channel without technical details. Wait for
a maintainer to arrange a private exchange. Do not post secrets, sensitive
repositories or reproduction details publicly.

脆弱性の詳細は公開 Issue に書かず、GitHub の非公開報告機能が使えない場合は、
連絡方法の相談だけを Issue に投稿してください。
