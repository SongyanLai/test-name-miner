# Everything that the tests and the real program both need.
FROM python:3.13-slim AS base

WORKDIR /app

# Install the libraries before we copy our own code. Docker keeps finished steps
# in its cache, so a change in our code does not install everything again.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Show log lines at once.
ENV PYTHONUNBUFFERED=1


# Only for the tests: docker compose run --rm --build visualizer-tests
FROM base AS tests
RUN pip install --no-cache-dir pytest==9.2.0
COPY visualizer ./visualizer
COPY tests ./tests
CMD ["python", "-m", "pytest", "-p", "no:cacheprovider"]


# The real program. It does not need administrator rights.
FROM base
COPY visualizer ./visualizer
USER nobody
EXPOSE 8000
# One process, because the ranking is in its memory. Many threads, because every
# open browser tab keeps one thread busy.
CMD ["gunicorn", "--bind=0.0.0.0:8000", "--workers=1", "--threads=32", \
     "--graceful-timeout=1", "--no-control-socket", "visualizer.app:start()"]
