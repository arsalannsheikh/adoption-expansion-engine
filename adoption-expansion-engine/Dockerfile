FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 DATA_DIR=/data
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py engine_core.py engine_api.py ./
COPY .streamlit ./.streamlit
RUN mkdir -p /data
