FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml .
COPY src/ src/

RUN pip install --no-cache-dir -e .

ENV MCP_TRANSPORT=http \
    MCP_HOST=0.0.0.0 \
    MCP_PORT=8080 \
    LOG_LEVEL=INFO \
    PYTHONUNBUFFERED=1

EXPOSE 8080

ENTRYPOINT ["python", "-m", "mcp_enterprise"]
