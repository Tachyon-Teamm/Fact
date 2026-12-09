"""Build the Lambda package in infra/build/lambda without Docker.

Installs Linux arm64 / CPython 3.12 wheels from requirements/*.txt (boto3 is in the
runtime; pytest and uvicorn are dev-only) with `pip --platform`, or `uv pip
--python-platform` when the venv has no pip, then copies backend/, config/ and
data/corpus|reference/ next to them.
"""

import importlib.util
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "infra" / "build" / "lambda"
REQ_FILES = ["common", "a", "b", "c"]
EXCLUDE = {"boto3", "botocore", "pytest", "uvicorn"}
COPY_DIRS = ["backend", "config", "prompts", "data/corpus", "data/reference"]
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache", "raw")


def requirements() -> list[str]:
    reqs: list[str] = []
    for name in REQ_FILES:
        for line in (ROOT / "requirements" / f"{name}.txt").read_text().splitlines():
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            pkg = re.split(r"[<>=!~\[; ]", line, maxsplit=1)[0].lower()
            if pkg not in EXCLUDE and line not in reqs:
                reqs.append(line)
    return reqs


def install(reqs: list[str]) -> None:
    req_file = OUT.parent / "lambda-requirements.txt"
    req_file.write_text("\n".join(reqs) + "\n")
    if importlib.util.find_spec("pip"):
        cmd = [sys.executable, "-m", "pip", "install", "-r", str(req_file), "--target", str(OUT),
               "--platform", "manylinux2014_aarch64", "--platform", "manylinux_2_28_aarch64",
               "--implementation", "cp", "--python-version", "3.12", "--only-binary=:all:"]
    else:
        uv = shutil.which("uv")
        if not uv:
            sys.exit("Need pip or uv to build the Lambda package.")
        # Lambda python3.12 runs on AL2023 (glibc 2.34), so manylinux_2_28 wheels are fine.
        cmd = [uv, "pip", "install", "-r", str(req_file), "--target", str(OUT),
               "--python-platform", "aarch64-manylinux_2_28", "--python-version", "3.12",
               "--only-binary", ":all:"]
    print(" ".join(cmd))
    subprocess.run(cmd, check=True)


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    install(requirements())
    for rel in COPY_DIRS:
        src = ROOT / rel
        if src.is_dir():
            shutil.copytree(src, OUT / rel, ignore=IGNORE)
            print(f"copied {rel}/")
        else:
            print(f"WARNING: {rel}/ is missing; it is NOT in the Lambda package")
    for junk in OUT.rglob("__pycache__"):
        shutil.rmtree(junk, ignore_errors=True)
    size = sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file())
    print(f"built {OUT} ({size / 1e6:.1f} MB unzipped)")


if __name__ == "__main__":
    main()
