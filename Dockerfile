FROM python:3.12-slim
ARG SERVICE
WORKDIR /srv
COPY pyproject.toml ./
COPY packages ./packages
RUN pip install --no-cache-dir .
COPY services/${SERVICE}/app ./app
RUN useradd --create-home runner
USER runner
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
