"""Build a local wheel and a self-contained synthetic report for a release."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from prism_ui.sample import fixture


def build(tag):
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    if tag != "v" + version:
        raise SystemExit("The release tag must match pyproject.toml")
    output = ROOT / "dist" / tag
    output.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, "-m", "pip", "wheel", "--no-deps",
                    "--no-build-isolation", "-w", output, "."], cwd=ROOT, check=True)
    wheel = output / f"mergeprism-{version}-py3-none-any.whl"
    report = output / f"MergePrism-{version}.html"
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        refs = fixture(root)
        run = subprocess.run([sys.executable, ROOT / "mergeprism.py", "--html",
                              "--plan", "--junit", "prism.xml", "--isolate", "3",
                              *refs, "--", sys.executable, "check.py"],
                             cwd=root, stdout=subprocess.PIPE)
        if run.returncode != 1 or b"MemoryLab::budget" not in run.stdout:
            raise SystemExit("Unexpected demo result")
        report.write_bytes(run.stdout)
    checksums = "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n"
                        for p in (report, wheel))
    (output / "SHA256SUMS").write_text(checksums, encoding="ascii")


if __name__ == "__main__":
    build(sys.argv[1])
