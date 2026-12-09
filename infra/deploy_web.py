"""Build frontend/ against the deployed API and push it to Amplify Hosting (manual deploy).

Reads the fc-<env> stack outputs, runs `npm run build` with VITE_API_URL = FunctionUrl
(no trailing slash, VITE_USE_FIXTURES unset), zips dist/, then
create_deployment -> PUT zip -> start_deployment -> wait for SUCCEED.

Usage: python infra/deploy_web.py [--env dev] [--skip-build]
"""

import argparse
import io
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import boto3
import httpx

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
DIST = FRONTEND / "dist"
REGION = json.loads((ROOT / "config" / "models.json").read_text())["region"]


def stack_outputs(stack: str) -> dict[str, str]:
    cfn = boto3.client("cloudformation", region_name=REGION)
    outs = cfn.describe_stacks(StackName=stack)["Stacks"][0].get("Outputs", [])
    return {o["OutputKey"]: o["OutputValue"] for o in outs}


def build(api_url: str) -> None:
    npm = shutil.which("npm") or sys.exit("npm not found")
    # Process env beats frontend/.env* files in Vite, so force fixtures off explicitly.
    env = dict(os.environ, VITE_API_URL=api_url, VITE_USE_FIXTURES="0")
    subprocess.run([npm, "--prefix", str(FRONTEND), "run", "build"], env=env, check=True)
    host = api_url.split("//", 1)[1]
    if not any(host in p.read_text(errors="ignore") for p in (DIST / "assets").glob("*.js")):
        sys.exit(f"Build does not contain the API host {host}")


def zip_dist() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(DIST.rglob("*")):
            if p.is_file():
                z.write(p, arcname=p.relative_to(DIST).as_posix())  # index.html at zip root
    return buf.getvalue()


def deploy(app_id: str, branch: str, body: bytes) -> str:
    amp = boto3.client("amplify", region_name=REGION)
    dep = amp.create_deployment(appId=app_id, branchName=branch)
    r = httpx.put(dep["zipUploadUrl"], content=body, headers={"Content-Type": "application/zip"},
                  timeout=300)
    r.raise_for_status()
    job_id = dep["jobId"]
    amp.start_deployment(appId=app_id, branchName=branch, jobId=job_id)
    while True:
        status = amp.get_job(appId=app_id, branchName=branch, jobId=job_id)["job"]["summary"]["status"]
        print(f"amplify job {job_id}: {status}")
        if status == "SUCCEED":
            return job_id
        if status in ("FAILED", "CANCELLED"):
            sys.exit(f"Amplify deployment {job_id} {status}")
        time.sleep(5)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--env", default="dev")
    ap.add_argument("--skip-build", action="store_true")
    ap.add_argument("--api", help="API base URL baked into the site, e.g. http://localhost:8000 for the local engine")
    args = ap.parse_args()
    out = stack_outputs(f"fc-{args.env}")
    api_url = (args.api or out["FunctionUrl"]).rstrip("/")
    if not args.skip_build:
        build(api_url)
    body = zip_dist()
    print(f"zip {len(body) / 1e6:.2f} MB, VITE_API_URL={api_url}")
    deploy(out["AmplifyAppId"], out.get("AmplifyBranch", "main"), body)
    print(f"live: {out['AppUrl']}")


if __name__ == "__main__":
    main()
