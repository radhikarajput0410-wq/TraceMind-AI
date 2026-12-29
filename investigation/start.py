"""Start the API and Streamlit from the repository root."""

import os
import socket
import subprocess
import sys
import time

import httpx


def dashboard_port(host):
    # Container port mappings must stay fixed.
    ports = range(8501, 8521) if host == "127.0.0.1" else [8501]
    for port in ports:
        with socket.socket() as probe:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                probe.bind((host, port))
            except OSError:
                continue
            return port
    raise SystemExit(f"No dashboard port available on {host} ({ports[0]} to {ports[-1]}).")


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
        host = os.getenv("TRACEMIND_UI_HOST", "127.0.0.1")
        port = dashboard_port(host)
        if host == "127.0.0.1":
            print(f"TraceMind dashboard: http://{host}:{port}", flush=True)
        subprocess.run(
            [
                sys.executable,
                "-m",
                "streamlit",
                "run",
                "investigation/dashboard.py",
                "--server.address=" + host,
                f"--server.port={port}",
                "--browser.gatherUsageStats=false",
            ],
            check=True,
        )
    finally:
        if server.poll() is None:
            server.terminate()
            server.wait()
