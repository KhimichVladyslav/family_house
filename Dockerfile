# ===== BASE IMAGE =====
FROM python:3.13-slim AS base

# Не створювати .pyc файлів і не буферизувати вивід
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# ===== INSTALL SYSTEM DEPENDENCIES =====
RUN apt-get update && \
    apt-get install -y --no-install-recommends curl gcc libpq-dev && \
    rm -rf /var/lib/apt/lists/*

# ===== INSTALL PDM =====
RUN curl -sSL https://pdm-project.org/install-pdm.py | python3 -
ENV PATH="/root/.local/bin:$PATH"

# ===== COPY PROJECT FILES =====
COPY pyproject.toml pdm.lock ./
# Оновлюємо lock файл якщо він застарілий, потім встановлюємо залежності
RUN pdm lock || true
RUN pdm install --prod --no-editable

# ===== COPY SOURCE CODE =====
COPY app ./app
COPY .env.example .env
COPY README.md .

# ===== FINAL COMMAND =====
CMD ["pdm", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
