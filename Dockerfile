# The recipe for the container: a small Linux with Python, plus the tracker's files.
FROM python:3.13-slim

WORKDIR /app
COPY tracker.py server.py ./
COPY public ./public

# Show log lines at once, and don't run as the all-powerful root user.
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER 10001

EXPOSE 8080
CMD ["python", "server.py"]
