FROM python:3.12-slim

# Run the bot as an unprivileged user.
RUN useradd --create-home --uid 1000 appuser

WORKDIR /app

# Copy the project first so `pip install .` can build the package and read its
# runtime dependencies from pyproject.toml (dev extras are not installed).
COPY pyproject.toml main.py ./
COPY core/ ./core/
COPY adapters/ ./adapters/
COPY packs/ ./packs/

RUN pip install --no-cache-dir .

# The ./data bind mount (see docker-compose.yml) maps to /app/data; make sure
# the directory exists and is owned by the non-root user.
RUN mkdir -p /app/data && chown -R appuser:appuser /app

USER appuser

CMD ["python", "main.py"]
