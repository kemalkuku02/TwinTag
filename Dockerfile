FROM python:3.12-slim AS deps
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
FROM node:24-slim AS frontend
WORKDIR /ui
COPY package*.json .
RUN npm ci
COPY ui ui
COPY index.html *.tsx *.css tsconfig.json .
RUN npm run build
FROM deps
COPY *.py .
COPY migrations migrations
COPY examples examples
COPY models/ru-en-v2/base.cbm models/ru-en-v2/base.cbm
COPY --from=frontend /ui/dist dist
ENV STATE=/state
CMD ["python","-m","uvicorn","api:app","--host","0.0.0.0","--port","8080"]
