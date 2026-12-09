"""Write tests/fixtures/*.json from the samples (for A's frontend). Run: python -m backend.common.fixtures"""

import json
from pathlib import Path

from backend.common.models import Job, Step
from backend.common.samples import sample_bill_result, sample_result

OUT = Path(__file__).resolve().parents[2] / "tests" / "fixtures"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    steps = [Step(name="reading", detail="Reading your input", done=True),
             Step(name="searching", detail="Searching official sources", done=True)]
    files = {
        "job_done_claims.json": Job(job_id="sample-1", status="done", steps=steps, result=sample_result()),
        "job_done_bill.json": Job(job_id="sample-2", status="done", steps=steps, result=sample_bill_result()),
        "job_running.json": Job(job_id="sample-3", status="running", steps=steps[:1]),
        "job_error.json": Job(job_id="sample-4", status="error", error="We couldn't read that file. Try a clearer photo."),
    }
    for name, model in files.items():
        (OUT / name).write_text(json.dumps(model.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n")
    print(f"wrote {len(files)} fixtures to {OUT}")


if __name__ == "__main__":
    main()
