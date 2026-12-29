"""Three loopback-only HTTP services for simulated checkout. No real charges."""
import asyncio
import json
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from time import perf_counter
from typing import Literal
from uuid import UUID

import httpx
from fastapi import FastAPI, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field

ROLE = os.environ["SHOP_ROLE"]
PORT = int(os.environ["SHOP_PORT"])
COUNT = Counter("shopflow_requests", "Completed calls", ["service", "code"])
LATENCY = Histogram("shopflow_duration_seconds", "Service wall time", ["service"])


class Request(BaseModel):
    trace_id: UUID
    sku: Literal["book", "bag", "pen"]
    quantity: int = Field(ge=1, le=5)
    delay_ms: int = Field(ge=1, le=1000)
    payment_error: bool = False
    inventory_delay_ms: int = Field(default=10, ge=1, le=1000)


@asynccontextmanager
async def lifespan(app):
    async with httpx.AsyncClient(timeout=8, trust_env=False) as client:
        app.state.client = client
        yield


app = FastAPI(title=f"ShopFlow {ROLE}", lifespan=lifespan)


@app.get("/health")
def health():
    return {"service": ROLE, "run": os.environ["SHOP_RUN"]}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})


@app.post("/checkout" if ROLE == "order" else "/process")
async def process(item: Request):
    start = perf_counter()
    code = 200
    spans = {}
    failure = None
    if ROLE == "order":
        for name, port in [("inventory", PORT + 1), ("payment", PORT + 2)]:
            try:
                result = await app.state.client.post(
                    f"http://127.0.0.1:{port}/process", json=item.model_dump(mode="json")
                )
                code = result.status_code
                spans[name] = result.json()["elapsed_ms"]
            except httpx.RequestError as exc:
                failure = {"downstream": name, "error": type(exc).__name__}
                code = 502
            if code != 200:
                break
    elif ROLE == "inventory":
        await asyncio.sleep(item.inventory_delay_ms / 1000)
    else:
        await asyncio.sleep(item.delay_ms / 1000)
        if item.payment_error:
            code = 503

    elapsed = perf_counter() - start
    COUNT.labels(ROLE, str(code)).inc()
    LATENCY.labels(ROLE).observe(elapsed)
    event = dict(timestamp=datetime.now(timezone.utc).isoformat(),
                 trace_id=str(item.trace_id), service=ROLE, status=code,
                 elapsed_ms=round(elapsed * 1000, 3), spans=spans)
    if failure:
        event["failure"] = failure
    print(json.dumps(event), flush=True)
    return JSONResponse(event, status_code=code)
