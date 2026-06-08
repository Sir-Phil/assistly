FROM python:3.11-slim

# Copy uv binary into the clean python execution stage
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

# Copy dependency configuration vectors directly
COPY pyproject.toml uv.lock ./

# Install project dependencies into the system container layer
RUN uv sync --frozen --no-cache

# Copy the rest of the workspace application files
COPY . .

# Expose our FastAPI application communication boundary port
EXPOSE 8001

# Default command runs the live reloading web layer
CMD ["uv", "run", "uvicorn", "services.task_service.main:app", "--host", "0.0.0.0", "--port", "8001", "--reload"]