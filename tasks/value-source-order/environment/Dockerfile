FROM python:3.12-slim

# less is required by the upstream pager tests
RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates less \
    && rm -rf /var/lib/apt/lists/*

# click at the pinned base commit (unmodified upstream source)
ARG CLICK_REPO=https://github.com/pallets/click.git
ARG BASE_COMMIT=cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
WORKDIR /app
RUN git init -q . \
    && git remote add origin "$CLICK_REPO" \
    && git fetch -q --depth 1 origin "$BASE_COMMIT" \
    && git checkout -q FETCH_HEAD \
    && git -c user.name=clickforge -c user.email=clickforge@localhost tag base \
    && test "$(git rev-parse HEAD)" = "$BASE_COMMIT"

# click itself plus its test dependencies, installed at build time so that
# grading never needs network access
RUN pip install --no-cache-dir -e . "pytest==8.4.2"

ENV PYTHONDONTWRITEBYTECODE=1
