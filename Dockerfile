FROM ghcr.io/astral-sh/uv:0.13.12 AS uv
FROM python:3.12-slim
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --extra deploy --extra agent
COPY voxpilot/ voxpilot/
COPY migrations/ migrations/
COPY scripts/accounts.py scripts/__init__.py scripts/
COPY fixtures/ fixtures/
COPY reports/ reports/
COPY alembic.ini ./
RUN useradd -m -u 10001 app && mkdir -p /app/var && chown -R app:app /app/var
USER app
ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8012
CMD ["sh","-c","alembic upgrade head && exec uvicorn voxpilot.api.app:app --host 0.0.0.0 --port 8012 --workers 1 --no-access-log --log-level warning --ws-max-size 4096 --ws-max-queue 25"]
