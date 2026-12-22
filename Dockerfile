# Этап сборки зависимостей
FROM python:3.10-slim AS builder
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

# Финальный этап
FROM python:3.10-slim
WORKDIR /app
COPY --from=builder /root/.local /root/.local
COPY . .

# Устанавливаем системные зависимости для OpenCV и других библиотек
RUN apt-get update && apt-get install -y \
    libgl1 \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender-dev \
    libgomp1 \
    libxcb1 \
    libxcb-shm0 \
    libxcb-icccm4 \
    libxcb-util1 \
    && rm -rf /var/lib/apt/lists/*

ENV PATH=/root/.local/bin:$PATH
RUN mkdir -p /app/uploads/temp /app/uploads/verifications
EXPOSE 5000
CMD ["flask", "run", "--host=0.0.0.0"]