# backend/Dockerfile
# ------------------------------------------------------------
# Base image: ใช้ Python 3.10 (slim) เพื่อความเบาและเข้ากันได้กับระบบเดิม
# ------------------------------------------------------------
FROM python:3.10-slim AS base

# ------------------------------------------------------------
# Environment setup
# ------------------------------------------------------------
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=Asia/Bangkok

# ตั้ง working directory ใน container
WORKDIR /app

# ------------------------------------------------------------
# ติดตั้ง dependencies
# ------------------------------------------------------------
# คัดลอก requirements.txt ก่อน (เพื่อใช้ layer cache)
COPY requirements.txt .

RUN apt-get update && \
    apt-get install -y --no-install-recommends build-essential && \
    python -m pip install --upgrade pip && \
    pip install -r requirements.txt && \
    apt-get purge -y build-essential && \
    apt-get autoremove -y && \
    rm -rf /var/lib/apt/lists/*

# ------------------------------------------------------------
# คัดลอก source code ทั้งหมดเข้า container
# ------------------------------------------------------------
COPY . .

# ------------------------------------------------------------
# Expose port ของ backend
# ------------------------------------------------------------
EXPOSE 8000

# ------------------------------------------------------------
# Run command
# ------------------------------------------------------------
# คำสั่งรัน FastAPI backend (อย่าลืมแก้ path ให้ถูกกับโครงสร้างของคุณ)
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
