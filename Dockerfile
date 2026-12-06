FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    fonts-dejavu-core \
    fonts-liberation \
    fontconfig \
    make \
    git \
    && fc-cache -fv \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY pyproject.toml ./
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -e ".[dev]"

COPY . .
RUN pip install --no-cache-dir --no-deps -e .

ENV PYTHONPATH=/app/src
ENV MPLBACKEND=Agg
ENV PYTHONHASHSEED=0

CMD ["make", "all-small"]
