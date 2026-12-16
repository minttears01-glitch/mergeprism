"""Create a throwaway three-way regression and verify its detection."""
from pathlib import Path
import subprocess
import sys
import tempfile

CLI = Path(__file__).resolve().with_name("mergeprism.py")


from prism_ui.sample import fixture, git

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        refs = fixture(root)
        result = subprocess.run([sys.executable, CLI, *refs, "--", sys.executable,
                                 "check.py"], cwd=root, capture_output=True, text=True)
        print(result.stdout, end="")
        if result.returncode != 1 or result.stdout.count("pass ") != 7 or (
                "workers + batch + payload  <-- minimal failure" not in result.stdout):
            sys.exit(result.stderr or "Unexpected matrix")
