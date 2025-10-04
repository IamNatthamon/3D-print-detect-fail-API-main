# backend/storage.py
from __future__ import annotations

import logging
import os
from pathlib import Path

from backend.config import UPLOAD_DIR

# -------------------------------------------------------------------
# Initialization
# -------------------------------------------------------------------
Path(UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
_LOG = logging.getLogger(__name__)

# -------------------------------------------------------------------
# Functions
# -------------------------------------------------------------------
def save_upload(card_id: str, filename: str, content: bytes) -> str:
    """
    บันทึกไฟล์อัปโหลดจากผู้ใช้ลงใน UPLOAD_DIR
    - ใช้ชื่อไฟล์เป็น {card_id}{ext}
    - คงพฤติกรรมและสัญญา (signature/return) เหมือนเดิมทั้งหมด
    """
    # ดึงนามสกุลไฟล์ (เช่น .jpg, .png)
    _, ext = os.path.splitext(filename)

    # ป้องกัน edge case: ไม่มีนามสกุล
    safe_ext = ext or ".bin"

    # สร้าง path ปลายทาง (คงรูปแบบเดิม)
    dest_path = Path(UPLOAD_DIR) / f"{card_id}{safe_ext}"

    # บันทึกไฟล์แบบไบนารี
    try:
        with dest_path.open("wb") as file:
            file.write(content)
    except OSError as e:
        _LOG.error("Failed to save upload %s: %s", dest_path, e)
        raise

    _LOG.debug("Saved upload: %s (%d bytes)", dest_path, len(content))
    return str(dest_path)
