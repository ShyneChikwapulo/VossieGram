# Build the stylesheet with Node, which the running app does not need.
FROM node:22-slim AS css
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build:css

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --root-user-action=ignore -r requirements.txt
COPY . .
COPY --from=css /app/static/dist static/dist
ENV DJANGO_STATIC_MANIFEST=True LOG_FORMAT=json
RUN DJANGO_SECRET_KEY=build-only python manage.py collectstatic --noinput
# Run as an unprivileged user that can write only to the uploads folder.
RUN useradd --create-home --uid 10001 app && chown -R app:app media
USER app
EXPOSE 8000
CMD ["daphne", "--bind", "0.0.0.0", "--port", "8000", "config.asgi:application"]
