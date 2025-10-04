# backend/database.py
from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, Final, Iterable, List, Optional

# -------------------------------------------------------------------
# DB Path & DDL (คงโครงสร้างเดิม)
# -------------------------------------------------------------------
DB_PATH: Final[Path] = Path("backend/database.db")

DDL_CARDS: Final[str] = """
CREATE TABLE IF NOT EXISTS cards (
    card_id TEXT PRIMARY KEY,
    detected_image_url TEXT NOT NULL,
    status TEXT NOT NULL,               -- GOOD / FAIL
    scores_json TEXT NOT NULL,          -- {"normal print":0.0,"print header":0.0,"spaghetti":0.0}
    updated_at TEXT NOT NULL,           -- ISO8601
    model TEXT NOT NULL                 -- e.g. best.pt
);
"""

DDL_APIKEYS: Final[str] = """
CREATE TABLE IF NOT EXISTS apikeys (
    api_key TEXT PRIMARY KEY,           -- store SHA256 hash
    card_id TEXT NOT NULL REFERENCES cards(card_id) ON DELETE CASCADE,
    expires_at REAL NOT NULL,           -- epoch seconds
    used INTEGER NOT NULL DEFAULT 0     -- optional (0/1) if one-time key
);
"""

DDL_INDEXES: Final[str] = """
CREATE INDEX IF NOT EXISTS idx_keys_card ON apikeys(card_id);
CREATE INDEX IF NOT EXISTS idx_keys_exp ON apikeys(expires_at);
"""

# -------------------------------------------------------------------
# Connection helpers
# -------------------------------------------------------------------
def get_conn() -> sqlite3.Connection:
    """
    สร้างการเชื่อมต่อฐานข้อมูล SQLite
    - คงพฤติกรรมเดิม (ไม่เปิด foreign_keys pragma เพื่อไม่ให้เปลี่ยน behavior)
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """สร้างตาราง/ดัชนีที่จำเป็น (idempotent)"""
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(DDL_CARDS)
        cur.execute(DDL_APIKEYS)
        for stmt in (line for line in DDL_INDEXES.strip().splitlines() if line.strip()):
            cur.execute(stmt)
        conn.commit()

# -------------------------------------------------------------------
# Internal utils
# -------------------------------------------------------------------
def _sha256(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def _row_to_card(row: sqlite3.Row) -> Dict[str, Any]:
    """แปลงแถวจากตาราง cards -> dict สำหรับ API (คง schema เดิม)"""
    return {
        "card_id": row["card_id"],
        "detected_image_url": row["detected_image_url"],
        "status": row["status"],
        "scores": json.loads(row["scores_json"]),
        "updated_at": row["updated_at"],
        "model": row["model"],
    }

# -------------------------------------------------------------------
# Cards CRUD
# -------------------------------------------------------------------
def upsert_card(card: Dict[str, Any]) -> None:
    """
    บันทึกหรืออัปเดตการ์ดในตาราง cards
    - ถ้า card_id ยังไม่มี → INSERT
    - ถ้ามีแล้ว → UPDATE
    (คง signature/payload เดิม)
    """
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO cards (card_id, detected_image_url, status, scores_json, updated_at, model)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(card_id) DO UPDATE SET
                detected_image_url = excluded.detected_image_url,
                status = excluded.status,
                scores_json = excluded.scores_json,
                updated_at = excluded.updated_at,
                model = excluded.model
            """,
            (
                card["card_id"],
                card["detected_image_url"],
                card.get("status", "PENDING"),
                json.dumps(card.get("scores", {})),
                card.get("updated_at"),
                card.get("model", "unknown"),
            ),
        )
        conn.commit()


def get_card(card_id: str) -> Optional[Dict[str, Any]]:
    """ดึงการ์ดตาม card_id (ไม่พบ → คืน None)"""
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("SELECT * FROM cards WHERE card_id = ?", (card_id,))
        row = cur.fetchone()
        if not row:
            return None
        return _row_to_card(row)


def list_cards(limit: int = 50, cursor: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    ดึงรายการการ์ดเรียงตาม updated_at DESC จำกัดจำนวนตาม limit
    หมายเหตุ: พารามิเตอร์ cursor มีไว้เพื่อความเข้ากันได้ (ยังไม่ใช้งาน เหมือนเดิม)
    """
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("SELECT * FROM cards ORDER BY updated_at DESC LIMIT ?", (limit,))
        rows = cur.fetchall()
        return [_row_to_card(r) for r in rows]

# -------------------------------------------------------------------
# API Keys (hashed)
# -------------------------------------------------------------------
def create_apikey(card_id: str, ttl_seconds: int) -> Dict[str, Any]:
    """
    สร้าง API key แบบสุ่ม (คืนค่า plain key) และบันทึก hash ลง DB
    (คงพฤติกรรม/ฟิลด์คืนค่าเดิม)
    """
    plain_key = secrets.token_urlsafe(32)
    key_hash = _sha256(plain_key)
    expires_at = time.time() + ttl_seconds

    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO apikeys(api_key, card_id, expires_at, used) VALUES (?, ?, ?, 0)",
            (key_hash, card_id, expires_at),
        )
        conn.commit()

    return {"api_key": plain_key, "card_id": card_id, "expires_at": expires_at}


def verify_apikey(api_key: str, card_id: str) -> bool:
    """
    ตรวจสอบว่า api_key ใช้ได้กับ card_id หรือไม่
    เงื่อนไข: มีอยู่จริง, ไม่หมดอายุ, ไม่ถูกใช้แล้ว, card_id ตรงกัน
    """
    now = time.time()
    key_hash = _sha256(api_key)

    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("SELECT card_id, expires_at, used FROM apikeys WHERE api_key = ?", (key_hash,))
        row = cur.fetchone()
        if not row:
            return False
        if row["card_id"] != card_id:
            return False
        if row["expires_at"] < now:
            return False
        if row["used"] == 1:
            return False
        return True


def mark_apikey_used(api_key: str) -> None:
    """ทำเครื่องหมายว่า api_key ถูกใช้งานแล้ว (คงพฤติกรรมเดิม)"""
    key_hash = _sha256(api_key)
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("UPDATE apikeys SET used = 1 WHERE api_key = ?", (key_hash,))
        conn.commit()


def get_card_id_by_apikey(api_key: str) -> Optional[str]:
    """
    คืน card_id ที่ผูกกับ api_key หากยังไม่หมดอายุและยังไม่ถูกใช้แล้ว
    ไม่พบหรือใช้ไม่ได้ → คืน None
    """
    now = time.time()
    key_hash = _sha256(api_key)

    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT card_id, expires_at, used FROM apikeys WHERE api_key = ?",
            (key_hash,),
        )
        row = cur.fetchone()
        if not row:
            return None
        if row["expires_at"] < now:
            return None
        if row["used"] == 1:
            return None
        return row["card_id"]
