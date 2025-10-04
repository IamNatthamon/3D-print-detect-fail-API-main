# backend/temp_store.py
from __future__ import annotations

import asyncio
import logging
import shutil
import tempfile
import time
from pathlib import Path
from typing import List, Tuple, Final

# -------------------------------------------------------------------
# Globals / Config
# -------------------------------------------------------------------
_LOG = logging.getLogger(__name__)

# โฟลเดอร์ temp กลางของระบบ
TMP_ROOT: Final[Path] = Path(tempfile.gettempdir()) / "3dprint_tmp"
TMP_ROOT.mkdir(parents=True, exist_ok=True)

# อายุไฟล์/โฟลเดอร์ (วินาที) — ปรับได้ตามต้องการ
# แนะนำ: 1 ชม.=3600, 1 วัน=86400, 7 วัน=604800
TTL_SECONDS: Final[int] = 60 * 60 * 24  # 1 วัน (คงค่าตามของเดิม)

# -------------------------------------------------------------------
# Session helpers
# -------------------------------------------------------------------
def session_dir(session_id: str) -> Path:
    """
    คืนค่าโฟลเดอร์ของ session ที่ TMP_ROOT/session_id
    สร้างโฟลเดอร์ให้เสมอหากยังไม่มี
    """
    d = TMP_ROOT / session_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def save_upload(session_id: str, filename: str, data: bytes) -> Path:
    """
    เซฟไฟล์อัปโหลดไว้ที่โฟลเดอร์ของ session และตั้งเวลาลบระดับ "ทั้งโฟลเดอร์"
    - พฤติกรรมเหมือนเดิมทุกอย่าง (ไม่มีการเปลี่ยนชื่อไฟล์)
    - เหมาะสำหรับ sliding TTL: เรียกหลายครั้งก็จะเลื่อนเวลาลบไปเรื่อย ๆ
    """
    d = session_dir(session_id)
    p = d / filename
    p.write_bytes(data)

    # ตั้งเวลาลบระดับโฟลเดอร์ (ซ้ำได้ ไม่เป็นไร)
    asyncio.create_task(schedule_cleanup(d, delay=TTL_SECONDS))
    _LOG.debug("Saved temp upload: %s (session=%s, ttl=%ds)", p, session_id, TTL_SECONDS)
    return p


def list_session_files(session_id: str) -> List[str]:
    """
    คืนชื่อไฟล์ทั้งหมดใน session (เป็นชื่อไฟล์ล้วน ไม่รวม path)
    ถ้าไม่มีโฟลเดอร์จะคืนลิสต์ว่าง
    """
    d = TMP_ROOT / session_id
    if not d.exists():
        return []
    return [p.name for p in d.iterdir()]


async def schedule_cleanup(path_or_session: Path, delay: int = TTL_SECONDS) -> None:
    """
    ตั้งเวลาลบไฟล์/โฟลเดอร์หลัง delay วินาที
    - เรียกซ้ำได้โดยไม่ต้องยกเลิกงานเก่า (เราใช้การลบแบบ ignore errors)
    - ใช้กับทั้งไฟล์เดี่ยวและโฟลเดอร์ session ได้
    """
    await asyncio.sleep(delay)
    try:
        if path_or_session.is_file():
            path_or_session.unlink(missing_ok=True)
            _LOG.debug("Cleaned temp file: %s", path_or_session)
        elif path_or_session.is_dir():
            shutil.rmtree(path_or_session, ignore_errors=True)
            _LOG.debug("Cleaned temp dir: %s", path_or_session)
    except Exception as exc:
        # เงียบเพื่อไม่ให้ crash background task (คงพฤติกรรมเดิมไว้)
        _LOG.debug("Cleanup skipped (non-fatal): %s", exc)


def bump_session_ttl(session_id: str, delay: int = TTL_SECONDS) -> None:
    """
    ต่ออายุโฟลเดอร์ของ session (sliding TTL)
    เรียกทุกครั้งที่มีการเข้าถึงไฟล์ใน session นั้น ๆ
    """
    d = session_dir(session_id)  # ensure exists

    # touch ไฟล์ marker แสดงการเข้าถึกล่าสุด (optional; ไม่บังคับ)
    marker = d / ".last_access"
    try:
        marker.write_text(str(time.time()))
    except Exception:
        # ไม่ให้กระทบ flow หลัก
        pass

    # ตั้งเวลาลบใหม่ (ซ้ำได้ ไม่เป็นไร)
    asyncio.create_task(schedule_cleanup(d, delay=delay))
    _LOG.debug("Bumped session ttl: %s (+%ds)", session_id, delay)
