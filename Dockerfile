FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DB_PATH=/data/bot.sqlite3
WORKDIR /app
RUN mkdir /data && chown 10001:10001 /data
COPY main.py .
COPY english_bot ./english_bot
USER 10001:10001
CMD ["python", "main.py"]
