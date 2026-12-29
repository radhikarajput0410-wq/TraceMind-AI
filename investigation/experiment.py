"""Train a separate candidate, or evaluate a trusted local bundle and track it."""

import argparse
import json
from pathlib import Path

import joblib
import sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support
from sklearn.pipeline import Pipeline

from investigation.detection import (
    FEATURES,
    MODEL,
    RUNS,
    load_model,
    read_run,
    score,
    validate,
)


def train(folder, output):
    data = read_run(folder, labelled=True)
    x = validate(data)
    y = data.set_index("trace_id").loc[x.trace_id, "is_anomaly"]
    if set(y) != {0, 1}:
        raise ValueError("Training needs both classes")
    pipeline = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median")),
            (
                "model",
                RandomForestClassifier(
                    n_estimators=300,
                    max_depth=12,
                    min_samples_leaf=3,
                    class_weight="balanced",
                    random_state=42,
                    n_jobs=-1,
                ),
            ),
        ]
    ).fit(x[FEATURES], y)
    output.parent.mkdir(exist_ok=True, parents=True)
    with output.open("xb") as file:
        joblib.dump(
            {
                "model": pipeline,
                "features": FEATURES,
                "threshold": 0.54,
                "model_version": "candidate",
                "sklearn_version": sklearn.__version__,
                "training_run": folder.name,
            },
            file,
        )


def evaluate(folder, path):
    bundle = load_model(path, path.stat().st_mtime_ns)
    if folder.name in (bundle["training_run"], bundle.get("validation_run")):
        raise ValueError("Choose an independent evaluation run")
    data = read_run(folder, labelled=True)
    df, mode, threshold = score(data, path)
    y = data.set_index("trace_id").loc[df.trace_id, "is_anomaly"]
    pred = df.alert.astype(int)
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    p, r, f, _ = precision_recall_fscore_support(
        y, pred, average="binary", zero_division=0
    )
    metrics = {
        "precision": float(p),
        "recall": float(r),
        "f1": float(f),
        "tp": int(tp),
        "tn": int(tn),
        "fp": int(fp),
        "fn": int(fn),
    }
    return metrics, {
        "detector": mode,
        "threshold": threshold,
        "training": bundle["training_run"],
        "evaluation": folder.name,
        "sklearn": sklearn.__version__,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["train", "evaluate"])
    parser.add_argument("run", help="ShopFlow V2 folder ID")
    parser.add_argument("--model", type=Path)
    parser.add_argument("--track", action="store_true")
    parser.add_argument(
        "--register",
        action="store_true",
        help="Version the joblib bundle in the local MLflow registry",
    )
    args = parser.parse_args()
    folder = RUNS / args.run
    if args.action == "train":
        train(folder, args.model or MODEL.with_name("candidate.joblib"))
    else:
        path = args.model or MODEL
        metrics, params = evaluate(folder, path)
        print(json.dumps({"metrics": metrics, "params": params}, indent=2))
        if args.track or args.register:
            import mlflow

            mlflow.set_tracking_uri("http://127.0.0.1:5000")
            mlflow.set_experiment("TraceMind-Anomaly-Detection")
            with mlflow.start_run() as run:
                mlflow.log_params(params)
                mlflow.log_metrics(metrics)
                mlflow.log_artifact(str(path), "detector")
                mlflow.log_dict({"features": FEATURES}, "features.json")
                print(run.info.run_id)
                if args.register:
                    from mlflow import MlflowClient
                    from mlflow.exceptions import MlflowException

                    client = MlflowClient()
                    name = "TraceMind-Checkout-Bundle"
                    try:
                        client.create_registered_model(name)
                    except MlflowException as exc:
                        if exc.error_code != "RESOURCE_ALREADY_EXISTS":
                            raise
                    version = client.create_model_version(
                        name=name,
                        source=mlflow.get_artifact_uri("detector"),
                        run_id=run.info.run_id,
                        description="Trusted joblib bundle for investigation.detection",
                    )
                    print("Registered bundle", version.version)
