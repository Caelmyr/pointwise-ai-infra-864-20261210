FROM python:3.11-slim
WORKDIR /vibration
ENV PYTHONPATH=/vibration/src PYTHONDONTWRITEBYTECODE=1
COPY . /vibration
EXPOSE 8080
CMD ["python3", "-m", "vibe_review", "--db", "/var/bench/vibration.sqlite3", "serve", "--host", "0.0.0.0"]
