"""Publish just the validated model and version pin on the existing branch."""
import subprocess


import sklearn

from investigation.api import demo
from investigation.detection import ROOT, score


def prepare(model, target):
    if not model.is_file():
        raise SystemExit(f"Missing local model: {model}")
    rows, mode, threshold = score(demo(), model)
    if threshold is None or rows.score.isna().any() or not rows.alert.iloc[7]:
        raise SystemExit("Model validation failed")
    print(mode, "threshold", threshold, "alerts", int(rows.alert.sum()))
    target.mkdir(exist_ok=True)
    (target / "detector.joblib").write_bytes(model.read_bytes())
    (target / "sklearn.txt").write_text(f"scikit-learn=={sklearn.__version__}\n", encoding="ascii")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


if __name__ == "__main__":
    branch = "feature/end-to-end"
    if git("branch", "--show-current") != branch or git("diff", "--name-only", "HEAD", "--", "deployment"):
        raise SystemExit("Use feature/end-to-end with no pending changes in deployment/")
    model = ROOT / "ml_engine/artifacts/anomaly_detector_v2.joblib"
    paths = ["deployment/detector.joblib", "deployment/sklearn.txt"]
    print("Destination:", git("remote", "get-url", "origin").split("/")[-1], branch)
    print("Anyone with repo access can download the model, including everyone for a public repo.")
    if input("Publish the trained model and version pin? Type YES: ").strip() == "YES":
        if any((ROOT / p).exists() and not git("ls-files", "--", p) for p in paths):
            raise SystemExit("Untracked deployment files exist. Refusing to overwrite them.")
        prepare(model, ROOT / "deployment")
        git("add", "-f", "--", *paths)
        if git("diff", "--cached", "--name-only", "--", *paths):
            print(git("commit", "-m", "Publish verified TraceMind detector for Render", "--only", "--", *paths))
        git("push", "origin", branch)
        print("Model pushed. Connect this branch to Render.")
    else:
        print("No upload.")
