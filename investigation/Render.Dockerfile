FROM python:3.11-slim
WORKDIR /app
COPY backend/requirements.txt backend/
COPY deployment/sklearn.txt deployment/
RUN pip install --no-cache-dir -r backend/requirements.txt -r deployment/sklearn.txt httpx aiosqlite "pandas>=2.2,<3" "langgraph>=1,<2" "streamlit>=1.51,<2" "altair>=5,<7" "pypdf>=5,<7" && useradd -m tracemind
COPY backend/app backend/app
COPY investigation/*.py investigation/
COPY investigation/shopflow.pdf investigation/
COPY .streamlit/config.toml .streamlit/
COPY deployment/detector.joblib /app/detector.joblib
ENV TRACEMIND_PUBLIC_DEMO=1 TRACEMIND_UI_HOST=0.0.0.0 STREAMLIT_SERVER_HEADLESS=true TRACEMIND_DEMO_DB=sqlite+aiosqlite:///:memory: TRACEMIND_MODEL=/app/detector.joblib
USER tracemind
RUN python -c "from investigation.api import analyze,demo; d=analyze(demo()); assert d['threshold'] is not None and d['rows'][7]['alert']; print(d['mode'])"
EXPOSE 8501
CMD ["python","-m","investigation.start"]
