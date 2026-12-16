import subprocess


def git(root, *args):
    return subprocess.check_output(["git", "-C", root, "-c", "user.name=Demo",
        "-c", "user.email=demo@example.invalid", "-c", "commit.gpgsign=false",
        *args], text=True).strip()


def fixture(root):
    git(root, "init", "-q", "-b", "main")
    names = ["workers", "batch", "payload"]
    for name in names:
        (root / name).write_text("1")
    (root / "check.py").write_text("""from pathlib import Path
from math import prod
memory = prod(int(Path(key).read_text()) for key in ('workers', 'batch', 'payload'))
failure = '<failure/>' if memory > 6 else ''
Path('prism.xml').write_text('<testsuite name="MemoryLab"><testcase name="budget">' +
                             failure + '</testcase></testsuite>')
if memory > 6:
    raise SystemExit(f"{memory} MiB exceeds 6 MiB budget")
""")
    git(root, "add", ".")
    git(root, "commit", "-qm", "6 MiB memory budget")
    for name in names:
        git(root, "checkout", "-qb", name, "main")
        (root / name).write_text("2")
        git(root, "commit", "-qam", "Double " + name)
    git(root, "checkout", "-q", "main")
    return names
