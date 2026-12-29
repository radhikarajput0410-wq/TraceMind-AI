"""Start the API and Streamlit from the repository root."""

import os
import subprocess
import sys
import time

import httpx

if __name__ == "__main__":
    server = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "investigation.api:app",
            "--host",
            "127.0.0.1",
            "--port",
            "8010",
        ]
    )
    try:
        with httpx.Client(trust_env=False, timeout=1) as client:
            for _ in range(120):
                if server.poll() is not None:
                    raise SystemExit("API startup failed, check the error above.")
                try:
                    if client.get("http://127.0.0.1:8010/api/v1/runs").is_success:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.5)
            else:
                raise SystemExit("API startup timed out")
        subprocess.run(
            [
                sys.executable,
                "-m",
                "streamlit",
                "run",
                "investigation/dashboard.py",
                "--server.address=" + os.getenv("TRACEMIND_UI_HOST", "127.0.0.1"),
                "--server.port=8501",
                "--browser.gatherUsageStats=false",
            ],
            check=True,
        )
    finally:
        if server.poll() is None:
            server.terminate()
            server.wait()
