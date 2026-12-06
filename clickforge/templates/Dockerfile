FROM python:3.12-slim

# system packages needed to fetch the repository and run its upstream tests
RUN apt-get update \
    && apt-get install -y --no-install-recommends {{APT_PACKAGES}} \
    && rm -rf /var/lib/apt/lists/*

# target repository at the pinned base commit (unmodified upstream source)
ARG REPO_URL={{REPO_URL}}
ARG BASE_COMMIT={{BASE_COMMIT}}
WORKDIR /app
RUN git init -q . \
    && git remote add origin "$REPO_URL" \
    && git fetch -q --depth 1 origin "$BASE_COMMIT" \
    && git checkout -q FETCH_HEAD \
    && git -c user.name=clickforge -c user.email=clickforge@localhost tag base \
    && test "$(git rev-parse HEAD)" = "$BASE_COMMIT"

# the project itself plus its test dependencies, installed at build time so that
# grading never needs network access
RUN pip install --no-cache-dir -e . {{TEST_REQUIREMENTS}}

ENV PYTHONDONTWRITEBYTECODE=1
