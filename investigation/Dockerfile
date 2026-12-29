FROM python:3.11-slim
WORKDIR /app
COPY backend/requirements.txt backend/
COPY shopflow/requirements.txt shopflow/
COPY investigation/requirements.txt investigation/
RUN python -m pip install --no-cache-dir -r investigation/requirements.txt && useradd -m tracemind && mkdir /state && chown tracemind /state
COPY backend/app backend/app
COPY investigation investigation
COPY .streamlit/config.toml .streamlit/
COPY shopflow/*.py shopflow/
ENV TRACEMIND_UI_HOST=0.0.0.0 TRACEMIND_DEMO_DB=sqlite+aiosqlite:////state/demo.db STREAMLIT_SERVER_HEADLESS=true
USER tracemind
EXPOSE 8501
CMD ["python", "-m", "investigation.start"]
