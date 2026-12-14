FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
RUN useradd --create-home --uid 10001 crm
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY --chown=crm:crm . .
USER crm
EXPOSE 8000
CMD ["./scripts/start.sh"]
