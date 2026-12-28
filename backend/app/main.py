from backend.app.db.session import lifespan
from fastapi import FastAPI

from backend.app.api.v1.incidents import (
    router as incident_router
)

from backend.app.core.config import settings

from backend.app.core.middleware import (
    request_logging_middleware
)

from backend.app.core.exceptions import (
    global_exception_handler
)


# ---------------- APPLICATION INITIALIZATION ----------------

app = FastAPI(
    lifespan=lifespan,
    title=settings.APP_NAME,
    description="AI-powered incident investigation platform",
    version=settings.APP_VERSION,
    debug=settings.DEBUG
)


# ---------------- MIDDLEWARE ----------------

app.middleware("http")(request_logging_middleware)


# ---------------- EXCEPTION HANDLERS ----------------

app.add_exception_handler(
    Exception,
    global_exception_handler
)


# ---------------- ROUTERS ----------------

app.include_router(
    incident_router,
    prefix="/api/v1"
)


# ---------------- ROOT ENDPOINT ----------------

@app.get("/")
def root():

    return {
        "message": f"Welcome to {settings.APP_NAME}",
        "version": settings.APP_VERSION
    }


# ---------------- HEALTH CHECK ----------------

@app.get("/health")
def health_check():

    return {
        "status": "healthy",
        "service": "tracemind-api"
    }


# ---------------- APPLICATION INFO ----------------

@app.get("/api/v1/info")
def api_info():

    return {
        "application": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.APP_ENV,
        "developer": "Radhika Rajput",
        "status": "under development"
    }