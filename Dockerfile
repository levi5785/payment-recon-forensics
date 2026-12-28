FROM python:3.11-slim

WORKDIR /app

COPY pyproject.toml Makefile ./
COPY config ./config
COPY data ./data
COPY sql ./sql
COPY src ./src
COPY scripts ./scripts
COPY experiments ./experiments
COPY tests ./tests
COPY tools ./tools
COPY docs ./docs
COPY README.md CHANGELOG.md LICENSE ./

ENV PYTHONPATH=/app/src
ENV PYTHONDONTWRITEBYTECODE=1

RUN python3 -m payment_recon_forensics.cli --help > /dev/null

ENTRYPOINT ["python3", "-m", "payment_recon_forensics.cli"]
CMD ["audit", "--fixture", "data/fixtures/payment_batch_seed42.json"]
