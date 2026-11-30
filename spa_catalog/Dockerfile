ARG PYTHON_IMAGE=python:3.13-slim
FROM ${PYTHON_IMAGE}

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

COPY spa_catalog/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY spa_catalog /app/spa_catalog

RUN useradd --create-home appuser
USER appuser
EXPOSE 8000
CMD ["uvicorn", "spa_catalog.main:app", "--host", "0.0.0.0", "--port", "8000"]
