# TraceMind AI

Investigate a slow checkout from a single trace. Replay a local ShopFlow workload, inspect service timings, find a troubleshooting procedure, and save an incident for human review. No API key or cloud subscription is needed for the default workflow.

[Open the hosted demo](https://tracemind-ai-1d6h.onrender.com/)

## Follow a checkout in one minute

1. In Overview select **Review alert**. The sample prioritizes request 8 because checkout returned HTTP 503.
2. Open **Trace investigation** and click **Investigate trace**. Of 348 ms, payment took 295 ms and inventory took 35 ms. The remaining 18 ms are outside those spans. The downstream payment status confirms a 503. The infrastructure cause remains unknown.
3. In the hosted **Runbook search**, try `stock lookup delayed` and then `latency`. The first retrieves INV-SLOW. The second asks for more evidence.
4. Open **Copilot**. Ask “Why is checkout slow?”, then “And inventory?” and “What should I check next?”. The selected request supplies measurements. A service follow-up changes the suggested procedure, never the observed trace. The last eight exchanges are kept in session and reset on selection changes. Public Q&A uses intent rules and PDF retrieval. With a provider selected locally, the first question also requests an optional trace summary. Chat text stays local unless you enable the separate Groq chat option.

The model flags a request. Timing and HTTP rules localize symptoms. Open **Follow-up and source PDF** to verify the cited page in the [ShopFlow guide](investigation/shopflow.pdf). Each of its six pages documents one simulated procedure. The app extracts three passages per page at startup. Search blends lexical similarity (85%, the stronger of passage TF-IDF for multi-term matches and 70/30 word/character TF-IDF over search terms) with the best passage cosine similarity (15%, eight-dimensional latent semantic analysis learned from this guide). SQLite stores normalized vectors in memory per thread and computes exact cosine matches. No embedding API or external vector database is needed. Shared single terms, lexical scores below 0.13 or a lead below 0.035 return UNKNOWN. These are heuristics, not calibrated probabilities. The hosted app uses templates. Local optional LLMs draft explanations from evidence and guidance. The public demo has no access to private incident history.

## Read the trace

**Review alert**, **Trace investigation** and the paused **Live monitor** show the same service map and waterfall. Checkout calls both services in sequence. A missing status stays unknown. The chart packs the child durations together and places the remaining time at the end for display. Span start times are unavailable. Expand rows to see the time share or align starts to compare duration. If children exceed the parent, only independent lengths are shown.

For sample request 8, payment took 295 of 348 ms (84.8%). That is a useful lead for investigation. Timing alone cannot establish the infrastructure cause.

## Live monitor

Turn on **Live monitor · simulated traffic** for an independent session. Select a profile and enable **Auto-refresh**. The first 24 synthetic requests are ready immediately. Each active refresh adds six requests roughly every three seconds. Synthetic completion times model load independently of wall time. Switching profiles starts a fresh stream. Pause before leaving the monitor.

The detector receives the previous 20 measurements and the new batch. Only new results enter the rolling 120-request window. Severity is a demo policy per flagged request. Detector-only flags are Medium. HTTP 5xx responses are High, escalating to Critical from the third consecutive 5xx until a successful response. These are per-request alerts, not confirmed incidents.

Pause to export flagged rows or **Investigate alert** for evidence and a cited PDF procedure. No database tickets, external notifications or actual checkout traffic are generated. Streams reset with the browser session.

## Quick start on Windows

From the repository root in Anaconda Prompt, use the environment where you trained the model.

```bat
conda activate tracemind
start_tracemind.cmd
```

On a fresh machine with Python 3.11 use a virtual environment, then run these commands from the root.

```sh
python -m pip install -r investigation/requirements.txt
python -m investigation.start
```

Open [the dashboard](http://127.0.0.1:8501) and [API docs](http://127.0.0.1:8010/docs). Stop both with Ctrl+C. Keep the app on localhost. It has no login or tenant isolation.

### 90-second demo

1. Choose **example** and select the HTTP 503 checkout. With demo rules there are 5 alerts among 12 requests.
2. Select **Investigate trace**. The order took 348 ms, including a 295 ms payment span. The payment event confirms HTTP 503. Without downstream evidence the same checkout error is marked unconfirmed.
3. Inspect the PAY-503 runbook and download the evidence JSON. A plausible location of failure is a hypothesis, not proof of an underlying infrastructure cause.
4. Select **Confirm and save incident**. Confirming twice creates one ticket per trace. Open **Incident queue**, inspect the saved evidence and select **Resolve**.
5. Choose a completed ShopFlow run from the sidebar. Each run uses measured latencies with simulated faults. Replay reads features and payment logs without opening labels.

## Model and data

The sidebar identifies the active detector. A trusted local bundle at
`ml_engine/artifacts/anomaly_detector_v2.joblib` enables the trained classifier. When absent, explicit demo rules flag inventory over 125 ms, payment over 140 ms, order over 265 ms or HTTP 5xx. Missing or incompatible model versions should be investigated before reporting ML results. Never load untrusted joblib files.

The original notebook bundle used scikit-learn 1.9.1. Keep its original environment. If you cannot use that environment, run the following command to generate two new local workloads, train a separate candidate and evaluate it on the second run.

```sh
python -m investigation.bootstrap
```

The command prints the candidate path, evaluation run ID and Windows commands to select the model. On Linux set TRACEMIND_MODEL to that path with export. Restart the app and select the evaluation run. Generated artifacts stay local. The candidate does not replace the notebook bundle.

For individual experiments use the folder IDs printed by ShopFlow. Replace TRAIN_ID and EVAL_ID below with different IDs. Training refuses to overwrite the output.

```sh
python -m shopflow.v2 --cycles 8 --seed 603 --concurrency 4
python -m shopflow.v2 --cycles 5 --seed 704 --concurrency 8
python -m investigation.experiment train TRAIN_ID
python -m investigation.experiment evaluate EVAL_ID --model ml_engine/artifacts/candidate.joblib
```

The Random Forest receives 19 features including previous-request windows, trends and completion gaps. Each batch starts with empty history. Missing warm-up features use training medians. Callers should send the previous 20 completions with a new request and inspect the last result. An alert fires at model score ≥ 0.54 or HTTP 5xx. The score alone excludes the HTTP rule.

The [original simulation report](https://github.com/radhikarajput0410-wq/TraceMind-AI/blob/cf45ff18d00b78c15692ffd51e0e230dbd064e48/ml_engine/reports/final_generalization_report.csv) records 249 detected anomalous requests, 6 misses and 58 false positives on 1,304 held-out checkouts. Precision was 81.11%, recall 97.65% and F1 88.61%. These are request-level metrics from the original frozen model. Fresh runs vary. Concurrent bursts occur primarily in healthy controls, so completion gaps can reveal simulator scheduling. Test with mixed concurrency before any production claims.

## Investigation architecture

- FastAPI exposes GET /api/v1/runs and /runs/{run_id}, POST /api/v1/detect (rows), /investigate (one measurement), /review (one measurement), and the existing /incidents CRUD routes under /api/v1.
- LangGraph runs evidence localization, hybrid retrieval over six PDF pages, and explanation. Service timing rules assume sequential downstream calls. The default explanation is deterministic. For local retrieval-augmented generation set TRACEMIND_OLLAMA_MODEL to an installed Ollama model name before launching. Ollama uses localhost port 11434. Drafts are labelled and fall back to evidence on connection failure. Review stores evidence and the original runbook recommendation.
- The MCP stdio server runs separately via `python -m investigation.tools`. Configure your client with the project root as working directory and the environment's Python executable. It offers lookup_runbook and open_incidents. The second tool needs the local API.
- SQLite saves tickets in tracemind-demo.db by default. For the existing PostgreSQL setup, configure .env using .env.example, start `docker compose up -d postgres`, run `python -m alembic upgrade head`, set `TRACEMIND_POSTGRES=1` in the app shell and restart. SQLite and Postgres have separate data.

## Optional MLflow

In a separate environment install the full mlflow 3.x package and start a local tracking server.

```sh
mlflow server --host 127.0.0.1 --port 5000 --backend-store-uri sqlite:///mlflow.db --artifacts-destination ./mlartifacts
```

From the application environment run the evaluation command with --track or --register. The latter creates a versioned TraceMind-Checkout-Bundle artifact with run metrics and the feature list. It is a joblib bundle for the local scorer, not a standalone MLflow serving endpoint. Registration never changes the active model.

## Checks and packaging

```sh
python -m pip install -r backend/requirements-dev.txt
python -m pytest backend/tests tests/test_investigation.py
python -m unittest shopflow.test_v2
docker build -f investigation/Dockerfile -t tracemind-local .
docker run --rm -p 127.0.0.1:8501:8501 -v tracemind-state:/state tracemind-local
```

The container exposes the dashboard only and starts in sample mode. Local model files, run folders and .env are excluded. Use the native launcher for the API docs and MCP integration.

### Verify a running demo

Leave the app running and run `python -m investigation.diagnose` from the project root in a second activated terminal. Check the detector and threshold. PASS verifies a 503 alert and database access even in demo mode. Demo rules indicate that the trained bundle is missing.

Resolve an incident, then investigate another alert for the same service. The dashboard searches recent resolved incidents for similar evidence. Treat matches as context and verify the current trace independently.

### Optional hosted drafts

Local mode requires no hosted key. To enable Gemini or Groq, put GEMINI_API_KEY or GROQ_API_KEY in the ignored root .env file. In Anaconda Prompt set the matching model before starting the app, for example `set "TRACEMIND_GROQ_MODEL=your-model-id"` or `set "TRACEMIND_GEMINI_MODEL=your-model-id"`. Substitute a model available to your account. Restart and explicitly select the provider in the sidebar.

Hosted generation sends the service hypothesis, timing and HTTP evidence and runbook guidance to that provider. Trace IDs and prior ticket text stay local. Check account quotas and pricing before enabling it. Saving an incident does not trigger generation.

### Optional conversational retrieval

With Groq selected locally, tick **Ask Groq about this trace**. This sends the current question and up to three previous questions, trace measurements and the retrieved guide to Groq. Keep identifying data and secrets out of questions. The server excludes trace IDs, timestamps and incident history from the automatic context. Review drafts against the trace. On provider errors the app shows guided answers. Public mode blocks this API.

### Evaluate PDF search

Run `python -m investigation.evaluate_search` to check 26 development queries including six expected abstentions. The initial implementation scored 24/26 and adding passage text improved this to 26/26 with LSA. These examples guided development and do not estimate performance on unseen traffic.

For optional local Sentence Transformer embeddings, run the following in Anaconda Prompt. Keep the same environment variables when launching the app. The one-time download uses Hugging Face. The application loads only local weights. Clear the variable to restore the lightweight Render default.

~~~bat
python -m pip install "sentence-transformers>=3.4,<6"
set "TRACEMIND_MINILM_DIR=%USERPROFILE%\tracemind-minilm"
python -c "import os; from sentence_transformers import SentenceTransformer; SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2', device='cpu', trust_remote_code=False).save(os.environ['TRACEMIND_MINILM_DIR'])"
python -m investigation.evaluate_search
~~~

### Isolated workflow check

Run `python -m investigation.smoke` from the project root. It loads the configured detector or demo rules and runs an in-process FastAPI checkout investigation, duplicate review and resolution against disposable in-memory SQLite. No running server is required. The container CI job also checks the launched dashboard and API with demo rules.

### Read-only portfolio demo

For a hosted preview, build the existing Docker image from the repository root with investigation/Dockerfile. Set `TRACEMIND_PUBLIC_DEMO=1` before startup. Expose only port 8501. Leave API keys, databases, runs and model files out of the image. The stock image uses demo rules on 12 simulated requests. Visitors can explore the sample, investigate a trace and download evidence. Hosted AI, ticket writes and incident history are disabled. Local development keeps the full workflow.

Preview the restricted mode locally after building the image and stopping the desktop dashboard.

```sh
docker run --rm -e TRACEMIND_PUBLIC_DEMO=1 -p 127.0.0.1:8501:8501 tracemind-local
```

### Deploy your trained model to a private Hugging Face Docker Space

From the project root in the activated Windows environment, check the local trusted model first. The first command creates a temporary package and uploads nothing.

```bat
python -m investigation.deploy_space
python -m pip install "huggingface_hub>=1,<2"
python -m investigation.deploy_space --create TraceMind-AI
```

Enter a Hugging Face write token at the hidden prompt. The script creates a new private Space under your account and refuses to overwrite an existing one. The upload includes app source and your trained model. No Groq key is needed. Keep the Space private if you want to restrict downloads of the model or source.

Open the printed Space URL and wait for Running. Verify the detector name, threshold and the alert count from the local check. Investigate request 8 and check for PAY-503. The demo intentionally omits ticket management and hosted AI. If a build fails, inspect the build log before creating another Space.

### Render from this repository

Run `python -m investigation.deploy_render` from the updated feature/end-to-end branch in the environment where you trained the detector. Confirm only if you want to share the trained model with everyone who can access this repository. A public repository makes it publicly downloadable. The command validates your trusted local model and commits the detector and scikit-learn pin only. It pushes the branch including any earlier unpushed commits.

Create a Render Blueprint from feature/end-to-end using render.yaml. Review the free plan before deploying. The Docker build requires the model. The dashboard serves simulated traces with evidence templates and no ticket access or hosted LLM calls.
