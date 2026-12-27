import json
import logging

import pytest

from uuid import UUID

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.app.core.config import (
    Settings,
    get_settings
)

from backend.app.core.logging_config import (
    JSONFormatter,
    setup_logging
)

from backend.app.core.middleware import (
    request_logging_middleware
)

from backend.app.core.exceptions import (
    global_exception_handler
)


# ---------------- SETTINGS TESTS ----------------

def test_settings_loading():

    settings = get_settings()

    assert settings.APP_NAME == "TraceMind AI"
    assert settings.APP_VERSION == "0.1.0"


def test_settings_cache():

    first = get_settings()
    second = get_settings()

    assert first is second


def test_invalid_environment():

    with pytest.raises(ValidationError):

        Settings(
            APP_ENV="invalid_environment",
            _env_file=None
        )


def test_secret_masking():

    settings = Settings(
        GROQ_API_KEY="dummy-test-key",
        _env_file=None
    )

    assert "dummy-test-key" not in repr(settings)


# ---------------- MIDDLEWARE TESTS ----------------

def test_request_id_header(client):

    response = client.get("/health")

    assert response.status_code == 200

    assert "X-Request-ID" in response.headers

    UUID(response.headers["X-Request-ID"])


def test_process_time_header(client):

    response = client.get("/health")

    assert "X-Process-Time-Ms" in response.headers

    duration = float(
        response.headers["X-Process-Time-Ms"]
    )

    assert duration >= 0


def test_unique_request_ids(client):

    first = client.get("/health")

    second = client.get("/health")

    assert (
        first.headers["X-Request-ID"]
        != second.headers["X-Request-ID"]
    )


# ---------------- LOGGING TESTS ----------------

def test_json_formatter():

    formatter = JSONFormatter()

    record = logging.LogRecord(
        name="tracemind",
        level=logging.INFO,
        pathname="test",
        lineno=1,
        msg="Test log message",
        args=(),
        exc_info=None
    )

    record.request_id = "test-123"

    result = json.loads(
        formatter.format(record)
    )

    assert result["message"] == "Test log message"
    assert result["level"] == "INFO"
    assert result["request_id"] == "test-123"
    assert "timestamp" in result


def test_logger_setup():

    first_logger = setup_logging()

    initial_handlers = list(first_logger.handlers)

    second_logger = setup_logging()

    # Verify same logger instance
    assert first_logger is second_logger

    # Verify duplicate handlers are not added
    assert second_logger.handlers == initial_handlers

    # Verify application JSON handler
    json_handlers = [
        handler
        for handler in second_logger.handlers
        if isinstance(handler.formatter, JSONFormatter)
    ]

    assert len(json_handlers) == 1

    # Verify propagation is disabled
    assert second_logger.propagate is False


# ---------------- EXCEPTION HANDLING ----------------

def test_global_exception_handler():

    test_app = FastAPI(debug=False)

    test_app.middleware("http")(
        request_logging_middleware
    )

    test_app.add_exception_handler(
        Exception,
        global_exception_handler
    )

    @test_app.get("/test-error")
    def error_endpoint():

        raise RuntimeError("Private error details")

    with TestClient(
        test_app,
        raise_server_exceptions=False
    ) as client:

        response = client.get("/test-error")

    assert response.status_code == 500

    data = response.json()

    assert data["success"] is False
    assert data["error"] == "Internal server error"

    assert "request_id" in data

    assert (
        data["request_id"]
        == response.headers["X-Request-ID"]
    )

    assert "Private error details" not in response.text