# backend/main.py
from __future__ import annotations

import logging
import mimetypes
from pathlib import Path
from typing import Final
from urllib.parse import unquote

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from backend.database import init_db
from backend.temp_store import TMP_ROOT
from . import cards

# -----------------------------------------------------
# App & DB initialization
# -----------------------------------------------------
app = FastAPI()
init_db()

# -----------------------------------------------------
# CORS (โปรดจำกัดโดเมนจริงในโปรดักชัน)
# -----------------------------------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],          # TODO: เปลี่ยนเป็นโดเมนจริง เช่น ["https://prints.example.com"]
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# -----------------------------------------------------
# Routers
# -----------------------------------------------------
app.include_router(cards.router)

# -----------------------------------------------------
# Constants & Logger
# -----------------------------------------------------
_LOG = logging.getLogger(__name__)

_NO_CACHE_HEADERS: Final[dict[str, str]] = {
    "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
    "Pragma": "no-cache",
    "Expires": "0",
}

# -----------------------------------------------------
# Helpers
# -----------------------------------------------------
def _resolve_safe_temp_path(sid: str, filename: str) -> Path:
    """
    แปลงชื่อไฟล์ (decode) + ป้องกัน path traversal
    คืนค่าเป็นพาธไฟล์ภายใต้ TMP_ROOT/sid เท่านั้น
    """
    safe_name = Path(unquote(filename)).name
    candidate = (TMP_ROOT / sid / safe_name).resolve()

    # อนุญาตเฉพาะไฟล์ที่อยู่ใต้ TMP_ROOT เท่านั้น
    if TMP_ROOT not in candidate.parents and candidate != TMP_ROOT:
        raise HTTPException(status_code=400, detail="invalid path")

    return candidate

def _guess_mime(path: Path) -> str:
    mime, _ = mimetypes.guess_type(str(path))
    return mime or "application/octet-stream"

# -----------------------------------------------------
# Serve temp results
# -----------------------------------------------------
@app.get("/temp/results/{sid}/{filename}")
def serve_result(sid: str, filename: str):
    """
    ส่งไฟล์ผลลัพธ์ชั่วคราวกลับให้ผู้ใช้
    - ไม่เปลี่ยนสคีมาหรือรูปแบบการตอบกลับจากของเดิม
    """
    path = _resolve_safe_temp_path(sid, filename)

    if not path.exists():
        raise HTTPException(status_code=404, detail="result not found or expired")

    mime = _guess_mime(path)
    _LOG.debug("[serve_result] %s => %s", path, mime)

    return FileResponse(str(path), media_type=mime, headers=_NO_CACHE_HEADERS)

# -----------------------------------------------------
# Static frontend assets
# -----------------------------------------------------
frontend_root = Path(__file__).resolve().parent.parent / "frontend"
frontend_static = frontend_root / "static"
app.mount("/static", StaticFiles(directory=frontend_static), name="static")

# -----------------------------------------------------
# Serve index.html
# -----------------------------------------------------
frontend_index = frontend_root / "index.html"

@app.get("/", response_class=HTMLResponse)
def read_index():
    # คงพฤติกรรมเดิม (อ่านไฟล์เป็นข้อความและส่งกลับ)
    try:
        return frontend_index.read_text(encoding="utf-8")
    except FileNotFoundError:
        # เพิ่มข้อความผิดพลาดที่ชัดเจนขึ้น (แทนการ throw ทั่วไป)
        raise HTTPException(status_code=500, detail="frontend index not found")
