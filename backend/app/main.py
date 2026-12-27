from fastapi import FastAPI

from backend.app.api.v1.incidents import router as incident_router


app = FastAPI(
    title="TraceMind AI",
    description="AI-powered incident investigation platform",
    version="0.1.0"
)


app.include_router(
    incident_router,
    prefix="/api/v1"
)


@app.get("/")
def root():
    return {
        "message": "Welcome to TraceMind AI",
        "version": app.version
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "tracemind-api"
    }


@app.get("/api/v1/info")
def api_info():
    return {
        "application": app.title,
        "version": app.version,
        "environment": "development",
        "developer": "Radhika Rajput",
        "status": "under development"
    }