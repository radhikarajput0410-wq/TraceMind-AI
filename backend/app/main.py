from fastapi import FastAPI

app = FastAPI(
    title="TraceMind AI",
    description="AI-powered incident investigation platform",
    version="0.1.0"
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
        "status":"under development"}
