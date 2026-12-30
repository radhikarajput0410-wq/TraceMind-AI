"""Export a new standalone Docker repository without sending files anywhere."""
from pathlib import Path
import subprocess

from investigation.deploy_space import package
from investigation.detection import ROOT

BLUEPRINT = """services:
  - type: web
    name: tracemind-ai
    runtime: docker
    plan: free
    healthCheckPath: /_stcore/health
    envVars:
      - key: PORT
        value: "8501"
      - key: OPENBLAS_NUM_THREADS
        value: "1"
      - key: OMP_NUM_THREADS
        value: "1"
"""


def export(folder: Path, model: Path):
    if folder.exists():
        raise SystemExit(f"Choose an unused output location. Already exists: {folder}")
    if not model.is_file():
        raise SystemExit(f"Missing trained model: {model}")
    folder.mkdir()
    package(folder, model)
    (folder / "render.yaml").write_text(BLUEPRINT, encoding="utf-8")
    (folder / "README.md").write_text(
        "# TraceMind AI on Render\n\nKeep this repository private. It contains the trained detector. "
        "The web dashboard is a public read-only demonstration with simulated data. "
        "Use the Render Blueprint in render.yaml. Check request 8 for PAY-503.\n",
        encoding="utf-8",
    )
    (folder / ".gitignore").write_text(".env*\n*.db\n__pycache__/\n", encoding="utf-8")


if __name__ == "__main__":
    target = ROOT.parent / "tracemind-render"
    export(target, ROOT / "ml_engine/artifacts/anomaly_detector_v2.joblib")
    subprocess.run(["git", "init", "-b", "main"], cwd=target, check=True)
    print("Ready for a separate PRIVATE GitHub repository:", target)
    print("No files uploaded.")
