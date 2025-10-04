# backend/config.py
from __future__ import annotations

from pathlib import Path
from typing import Final

# -------------------------------------------------------------------
# Detection / Model
# -------------------------------------------------------------------
CONF_THRESHOLD: Final[float] = 0.2           # เกณฑ์ความมั่นใจขั้นต่ำของ YOLO
MODEL_PATH: Final[str] = "backend/best.pt"   # คงเป็น str เพื่อความเข้ากันได้กับ YOLO()

# -------------------------------------------------------------------
# API Keys
# -------------------------------------------------------------------
KEY_TTL: Final[int] = 3600  # อายุคีย์ (วินาที)

# -------------------------------------------------------------------
# Upload / Result constraints
# -------------------------------------------------------------------
MAX_FILE_SIZE: Final[int] = 20 * 1024 * 1024  # 20 MB
ALLOWED_MIME: Final[set[str]] = {"image/jpeg", "image/png"}

# โฟลเดอร์ปลายทาง (คงค่าเป็นสตริงตามเดิมเพื่อไม่ให้ breaking change)
UPLOAD_DIR: Final[str] = "../uploads"
RESULT_DIR: Final[str] = "../results"

# ทางเลือกแบบ Path (ไม่บังคับใช้): เผื่อโมดูลต้องการ Path โดยตรง
UPLOAD_DIR_PATH: Final[Path] = Path(UPLOAD_DIR)
RESULT_DIR_PATH: Final[Path] = Path(RESULT_DIR)

__all__ = [
    "CONF_THRESHOLD",
    "KEY_TTL",
    "MAX_FILE_SIZE",
    "ALLOWED_MIME",
    "UPLOAD_DIR",
    "RESULT_DIR",
    "MODEL_PATH",
    # optional helpers
    "UPLOAD_DIR_PATH",
    "RESULT_DIR_PATH",
]
