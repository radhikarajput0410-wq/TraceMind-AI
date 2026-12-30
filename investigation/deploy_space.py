"""Check the trusted local detector and optionally create a private Docker Space."""
import argparse
from getpass import getpass
from pathlib import Path
import re
from shutil import copyfile
from tempfile import TemporaryDirectory

import sklearn

from investigation.api import demo
from investigation.detection import ROOT, score

CARD = """---
title: TraceMind AI
emoji: 🔎
colorFrom: blue
colorTo: green
sdk: docker
app_port: 8501
---

# TraceMind AI

Explore twelve simulated checkout traces. A Random Forest flags unusual requests
alongside an HTTP 5xx rule. Open Trace investigation, select a trace and click
Investigate trace to inspect the timing evidence and suggested runbook checks.
The hosted demo uses local evidence templates. No external AI service or ticket
database is connected. Suspected causes require independent verification.
"""

DOCKER = """FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -m -u 1000 appuser
COPY . .
ENV TRACEMIND_PUBLIC_DEMO=1 TRACEMIND_UI_HOST=0.0.0.0 STREAMLIT_SERVER_HEADLESS=true TRACEMIND_DEMO_DB=sqlite+aiosqlite:///:memory: TRACEMIND_MODEL=/app/detector.joblib
USER appuser
RUN python -c "from investigation.api import analyze,demo; d=analyze(demo()); assert d['threshold'] is not None and d['rows'][7]['alert']; print(d['mode'])"
EXPOSE 8501
CMD ["python", "-m", "investigation.start"]
"""


def package(folder, model):
    if not model.is_file():
        raise SystemExit(f"Missing trusted local model at {model}")
    rows, mode, threshold = score(demo(), model)
    if threshold is None or rows.score.isna().any() or not rows.alert.iloc[7]:
        raise SystemExit("Model check failed")
    print(f"{mode} | threshold {threshold} | {len(rows)} traces | {int(rows.alert.sum())} alerts")
    files = [".streamlit/config.toml", "investigation/shopflow.pdf"]
    files += ["investigation/" + name + ".py" for name in
              "api assistant copilot dashboard detection evaluate_search graph knowledge monitor start timeline trace_view".split()]
    files += ["backend/app/" + name + ".py" for name in (
        "api/v1/incidents core/config core/enums core/exceptions db/base db/session "
        "models/incident repositories/incident_repository schemas/incident services/incident_service"
    ).split()]
    for name in files:
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        copyfile(ROOT / name, target)
    copyfile(model, folder / "detector.joblib")
    requirements = (ROOT / "backend/requirements.txt").read_text(encoding="utf-8")
    requirements += "\npypdf>=5,<7\nhttpx\naiosqlite\npandas>=2.2,<3\njoblib>=1.4\nlanggraph>=1,<2\nstreamlit>=1.51,<2\naltair>=5,<7\n"
    requirements += f"scikit-learn=={sklearn.__version__}\n"
    for name, content in [("README.md", CARD), ("Dockerfile", DOCKER), ("requirements.txt", requirements)]:
        (folder / name).write_text(content, encoding="utf-8")
    print("Package ready. Includes detector.joblib and app code. Excludes .env, runs and tickets.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--create", metavar="SPACE_NAME")
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        package(folder, ROOT / "ml_engine/artifacts/anomaly_detector_v2.joblib")
        if not args.create:
            print("Local check only. Nothing uploaded.")
            return
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,80}", args.create):
            raise SystemExit("Use a Space name without a username or slash")
        from huggingface_hub import HfApi

        token = getpass("Hugging Face write token (hidden): ").strip()
        if not token:
            raise SystemExit("Token required")
        api = HfApi(token=token)
        repo = api.whoami()["name"] + "/" + args.create
        print("Creating private Space", repo)
        api.create_repo(repo_id=repo, repo_type="space", space_sdk="docker", private=True, exist_ok=False)
        print("https://huggingface.co/spaces/" + repo)
        api.upload_folder(repo_id=repo, repo_type="space", folder_path=str(folder))
        print("Uploaded. Check the Space build logs and wait for Running.")


if __name__ == "__main__":
    main()
