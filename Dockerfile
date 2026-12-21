FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install . \
    && useradd -r -u 10001 contain \
    && mkdir /app/data \
    && chown contain /app/data

USER contain
VOLUME /app/data

# Contain by default. Run the ticket bot with: python -m contain_support
CMD ["python", "-m", "contain"]
