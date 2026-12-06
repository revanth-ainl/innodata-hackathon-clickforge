FROM python:3.12-slim

# system packages needed to fetch the repository and run its upstream tests
RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# target repository at the pinned base commit (unmodified upstream source)
ARG REPO_URL=https://github.com/pallets/itsdangerous.git
ARG BASE_COMMIT=096c8d42545d3b68ea21a4f890fb2b2d8979c0bd
WORKDIR /app
RUN git init -q . \
    && git remote add origin "$REPO_URL" \
    && git fetch -q --depth 1 origin "$BASE_COMMIT" \
    && git checkout -q FETCH_HEAD \
    && git -c user.name=clickforge -c user.email=clickforge@localhost tag base \
    && test "$(git rev-parse HEAD)" = "$BASE_COMMIT"

# the project itself plus its test dependencies, installed at build time so that
# grading never needs network access
RUN pip install --no-cache-dir -e . "pytest==8.4.2" "freezegun==1.5.1"

ENV PYTHONDONTWRITEBYTECODE=1
