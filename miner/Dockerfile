# Everything that the tests and the real program both need.
FROM python:3.13-slim AS base

# git downloads the repositories.
RUN apt-get update \
    && apt-get install --yes --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install the libraries before we copy our own code. Docker keeps finished steps
# in its cache, so a change in our code does not install everything again.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Show log lines at once.
ENV PYTHONUNBUFFERED=1


# Only for the tests: docker compose run --rm --build miner-tests
FROM base AS tests
RUN pip install --no-cache-dir pytest==9.2.0 fakeredis==2.42.0
COPY miner ./miner
COPY tests ./tests
CMD ["python", "-m", "pytest", "-p", "no:cacheprovider"]


# The real program. It does not need administrator rights.
FROM base
COPY miner ./miner
USER nobody
CMD ["python", "-m", "miner"]
