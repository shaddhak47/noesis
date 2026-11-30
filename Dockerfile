FROM node:22-slim AS room-build
WORKDIR /room
COPY room/package.json room/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY room/build.mjs room/index.html room/room.css room/room.js room/art.svg room/sprig.svg ./
RUN npm run build

FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt ./
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY bot.py discussion.py ./
COPY .env.example ./
COPY --from=room-build /room/dist ./room/dist

EXPOSE 7860

CMD ["python", "bot.py", "-t", "webrtc", "--host", "0.0.0.0", "--port", "7860"]
