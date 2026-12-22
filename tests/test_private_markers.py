"""This repo is public: no tracked file may name private infrastructure. pre-push runs this on every push.
Run: python3 -I tests/test_private_markers.py"""
import re, subprocess, sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
PRIVATE_PAT = re.compile(
    r"tail[a-z0-9]+\.ts\.net|69nuts\.com|192\.168\.|100\.81\.|172\.30\.|10\.30\.30\."
    r"|strix-pasta|dcgs-mac-studio|pasta-infrastructure|solar-forecast|dash-internal"
)
tracked = subprocess.run(["git", "-C", str(SRC), "ls-files", "-z"], capture_output=True, text=True, check=True).stdout
paths = [SRC / name for name in tracked.split("\0") if name]
leaks = [str(p.relative_to(SRC)) for p in paths
         if p.is_file() and p != Path(__file__).resolve() and PRIVATE_PAT.search(p.read_text(errors="ignore"))]
if leaks:
    sys.exit(f"private infrastructure markers in this public repo: {leaks}")
print(f"private markers: none in {len(paths)} tracked files")
