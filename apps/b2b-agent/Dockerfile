FROM python:3.13-slim
RUN pip install --no-cache-dir uv==0.7.13
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PATH="/app/.venv/bin:$PATH"
COPY pyproject.toml uv.lock ./
COPY apps/bridget/pyproject.toml ./apps/bridget/pyproject.toml
COPY apps/b2b-agent/pyproject.toml ./apps/b2b-agent/pyproject.toml
RUN uv sync --frozen --no-dev --package b2b-agent --no-install-workspace
COPY apps/b2b-agent/src ./apps/b2b-agent/src
COPY docs/bootstrap/maple-street/business.json docs/bootstrap/maple-street/business.schema.json docs/bootstrap/maple-street/fixtures.json docs/bootstrap/maple-street/calls.json ./docs/bootstrap/maple-street/
RUN uv sync --frozen --no-dev --package b2b-agent \
    && useradd --create-home receptionist \
    && mkdir -p /app/.local/receptionist-phone \
    && chown -R receptionist:receptionist /app/.local
USER receptionist
EXPOSE 8002
CMD ["uvicorn", "receptionist.phone:create_app", "--factory", "--host", "0.0.0.0", "--port", "8002", "--workers", "1", "--no-access-log"]
