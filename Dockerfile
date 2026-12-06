# Runner image for ClickForge.
#
# The pipeline starts task containers itself, so the host Docker socket is mounted:
#
#   docker build -t clickforge .
#   docker run --rm -it \
#     -v /var/run/docker.sock:/var/run/docker.sock \
#     -v "$PWD:$PWD" -w "$PWD" \
#     -e ANTHROPIC_API_KEY \
#     clickforge all --count 5
#
# The repository is mounted at the same path inside and outside the container so
# that bind mounts created by the pipeline resolve on the host Docker daemon.
FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates curl \
    && install -m 0755 -d /etc/apt/keyrings \
    && curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc \
    && echo "deb [signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian bookworm stable" \
       > /etc/apt/sources.list.d/docker.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends docker-ce-cli \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir "harbor==0.25.*"

COPY clickforge /opt/clickforge/clickforge
COPY pyproject.toml README.md /opt/clickforge/
RUN pip install --no-cache-dir /opt/clickforge \
    && git config --global --add safe.directory '*'

ENTRYPOINT ["clickforge"]
CMD ["--help"]
