# backend/cards.py
from __future__ import annotations

import asyncio
import os
import secrets
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional, Final

import httpx
from fastapi import APIRouter, File, Header, HTTPException, Request, Response, UploadFile

from backend.config import ALLOWED_MIME, MAX_FILE_SIZE, KEY_TTL, MODEL_PATH
from backend.model import detect  # detect(..., out_dir=Path)
from backend.schemas import Card
from . import database as db
from backend.temp_store import (
    save_upload,       # save_upload(session_id, filename, data) -> Path
    schedule_cleanup,  # schedule_cleanup(Path, delay=TTL_SECONDS)
    session_dir,       # session_dir(session_id) -> Path
    TTL_SECONDS,
)

router = APIRouter()
_LOG = logging.getLogger(__name__)

# Cookies
SESSION_COOKIE: Final[str] = "session_id"
SESSION_MAX_AGE: Final[int] = 60 * 60 * 24 * 30  # 30 วัน


# ---------- helpers ----------
def _validate_upload(image: UploadFile) -> None:
    """ตรวจชนิดไฟล์อัปโหลดให้เป็น JPEG/PNG เท่านั้น"""
    if image.content_type not in ALLOWED_MIME:
        raise HTTPException(status_code=400, detail="Only JPEG/PNG allowed")


def _ensure_size_limit(content: bytes) -> None:
    """ตรวจขนาดไฟล์ไม่ให้เกิน MAX_FILE_SIZE"""
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=400, detail="File too large (max 20MB)")


def _get_or_set_session_id(request: Request, response: Response) -> str:
    """อ่าน session_id จากคุกกี้ ถ้าไม่มีให้สร้างใหม่และตั้งค่า"""
    sid = request.cookies.get(SESSION_COOKIE)
    if sid:
        return sid
    sid = secrets.token_urlsafe(16)
    # อายุ cookie ยาวกว่า temp TTL เพื่อคง session เดิม
    response.set_cookie(
        key=SESSION_COOKIE,
        value=sid,
        max_age=SESSION_MAX_AGE,
        httponly=True,
        samesite="lax",
    )
    return sid


def _result_name_from_detect(res: Dict) -> str:
    """
    ดึงชื่อไฟล์ผลลัพธ์จากผล detect:
    - ปกติใช้ res['result_name']
    - fallback: ถ้าให้ path มาใน 'detected_image_path' และไฟล์มีอยู่จริง → ใช้ชื่อไฟล์นั้น
    """
    result_name = res.get("result_name")
    if result_name:
        return result_name

    # fallback เดิม
    result_path = Path(res.get("detected_image_path", ""))
    if result_path.exists():
        return result_path.name

    raise HTTPException(status_code=500, detail="Detection output missing")


def _make_card_payload(card_id: str, sid: str, result_name: str, res: Dict) -> Dict:
    """สร้าง payload มาตรฐานคืนให้ frontend (คง schema/คีย์เดิมทั้งหมด)"""
    return {
        "card_id": card_id,
        "detected_image_url": f"/temp/results/{sid}/{result_name}",
        "status": res.get("status", "processed"),
        "scores": res.get("scores", {}),
        "updated_at": res.get("updated_at"),
        "model": os.path.basename(MODEL_PATH),
    }


async def notify_callback(callback_url: str, payload: dict) -> None:
    """fire-and-forget webhook callback (คงพฤติกรรมเดิม)"""
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            await client.post(callback_url, json=payload)
    except Exception as e:
        # คงพฤติกรรม: ไม่ทำให้ flow หลักล้ม
        _LOG.debug("[callback] POST %s failed: %s", callback_url, e)


# ---------- endpoints ----------
@router.post("/cards", response_model=Card, status_code=201)
async def create_card(
    request: Request,
    response: Response,
    image: UploadFile = File(...),
):
    # 1) validate + อ่านไฟล์
    _validate_upload(image)
    content = await image.read()
    _ensure_size_limit(content)

    # 2) session + card id
    sid = _get_or_set_session_id(request, response)
    card_id = secrets.token_hex(4)  # 8 ตัว

    # 3) เซฟไฟล์อัปโหลดลง temp + ตั้งเวลาลบ
    up_path: Path = save_upload(sid, image.filename, content)
    asyncio.create_task(schedule_cleanup(up_path, delay=TTL_SECONDS))

    # 4) รันโมเดล → เซฟผลไว้ใน temp ของ session เดียวกัน
    out_dir = session_dir(sid)
    res = detect(content, card_id=card_id, out_dir=out_dir)
    result_name = _result_name_from_detect(res)

    # 5) ตั้งเวลาลบไฟล์ผลลัพธ์
    result_path = out_dir / result_name
    asyncio.create_task(schedule_cleanup(result_path, delay=TTL_SECONDS))

    # 6) upsert DB + คืน payload
    payload = _make_card_payload(card_id, sid, result_name, res)
    db.upsert_card(payload)
    return payload


@router.post("/cards/{card_id}/apikey")
async def get_apikey(card_id: str):
    """สร้าง API key ใหม่ให้การ์ดที่ระบุ (TTL = KEY_TTL)"""
    rec = db.create_apikey(card_id, KEY_TTL)
    return rec


@router.post("/cards/{card_id}/replace", response_model=Card)
async def replace_card(
    request: Request,
    response: Response,
    card_id: str,
    image: UploadFile = File(...),
    x_api_key: Optional[str] = Header(default=None),
    x_callback_url: Optional[str] = Header(default=None),
):
    # 1) api key
    if not x_api_key:
        raise HTTPException(status_code=401, detail="Missing API key")
    if not db.verify_apikey(x_api_key, card_id):
        raise HTTPException(status_code=401, detail="API key expired/invalid")

    # 2) validate + session
    _validate_upload(image)
    content = await image.read()
    _ensure_size_limit(content)

    sid = _get_or_set_session_id(request, response)

    # 3) เซฟอัปโหลดชั่วคราว + cleanup
    up_path: Path = save_upload(sid, image.filename, content)
    asyncio.create_task(schedule_cleanup(up_path, delay=TTL_SECONDS))

    # 4) detect ใหม่แล้วเซฟผลลง temp
    out_dir = session_dir(sid)
    res = detect(content, card_id=card_id, out_dir=out_dir)
    result_name = _result_name_from_detect(res)

    result_path = out_dir / result_name
    asyncio.create_task(schedule_cleanup(result_path, delay=TTL_SECONDS))

    # 5) อัปเดต DB + คืน payload
    payload = _make_card_payload(card_id, sid, result_name, res)
    payload["updated_at"] = datetime.utcnow().isoformat()  # คงรูปแบบเดิม
    db.upsert_card(payload)

    # 6) ถ้ามี callback URL → fire-and-forget
    if x_callback_url:
        asyncio.create_task(notify_callback(x_callback_url, payload))

    # หมายเหตุ: one-time key (ตามคอมเมนต์เดิม)
    # db.mark_apikey_used(x_api_key)

    return payload


@router.get("/cards")
async def list_cards(limit: int = 50, cursor: str | None = None):
    """คืนรายการการ์ดล่าสุด (คง next_cursor=None ตามเดิม)"""
    items = db.list_cards(limit=limit, cursor=cursor)
    return {"items": items, "next_cursor": None}


@router.get("/cards/{card_id}", response_model=Card)
async def get_card(card_id: str):
    """คืนการ์ดตาม id (ไม่พบ → 404)"""
    card = db.get_card(card_id)
    if not card:
        raise HTTPException(status_code=404, detail="Card not found")
    return card


@router.post("/cards/genkey")
async def gen_card_and_key():
    """Gen card_id + api_key พร้อมใช้งาน (คงพฤติกรรมเดิม)"""
    card_id = secrets.token_hex(4)

    # บันทึก card ว่าง (ผ่าน NOT NULL)
    db.upsert_card({
        "card_id": card_id,
        "detected_image_url": "",
        "status": "PENDING",
        "scores": {},
        "updated_at": datetime.utcnow().isoformat(),
        "model": os.path.basename(MODEL_PATH),
    })
    rec = db.create_apikey(card_id, KEY_TTL)
    return {"card_id": card_id, **rec}


@router.post("/cards/gen_card")
async def gen_empty_card():
    """สร้าง card_id เปล่า (ยังไม่ gen key)"""
    card_id = secrets.token_hex(4)
    db.upsert_card({
        "card_id": card_id,
        "detected_image_url": "",
        "status": "PENDING",
        "scores": {},
        "updated_at": datetime.utcnow().isoformat(),
        "model": os.path.basename(MODEL_PATH),
    })
    return {"card_id": card_id, "message": "Card created and ready for upload"}


@router.post("/cards/gen_cardkey")
async def gen_card_and_key_together():
    """สร้างทั้ง card_id + api_key (เทียบเท่า gen_card + genkey รวมกัน)"""
    card_id = secrets.token_hex(4)
    db.upsert_card({
        "card_id": card_id,
        "detected_image_url": "",
        "status": "PENDING",
        "scores": {},
        "updated_at": datetime.utcnow().isoformat(),
        "model": os.path.basename(MODEL_PATH),
    })
    rec = db.create_apikey(card_id, KEY_TTL)
    return {"card_id": card_id, **rec}


@router.post("/cards/replace", response_model=Card)
async def replace_card_noid(
    request: Request,
    response: Response,
    image: UploadFile = File(...),
    x_api_key: str = Header(None),
    x_callback_url: str | None = Header(default=None),
):
    # 1) ดึง card_id จาก api_key
    if not x_api_key:
        raise HTTPException(status_code=401, detail="Missing API key")
    card_id = db.get_card_id_by_apikey(x_api_key)
    if not card_id:
        raise HTTPException(status_code=401, detail="API key expired/invalid")

    # 2) validate + session
    _validate_upload(image)
    content = await image.read()
    _ensure_size_limit(content)

    sid = _get_or_set_session_id(request, response)

    # 3) เซฟอัปโหลดชั่วคราว + ตั้งเวลาลบ
    up_path: Path = save_upload(sid, image.filename, content)
    asyncio.create_task(schedule_cleanup(up_path, delay=TTL_SECONDS))

    # 4) detect แล้วเซฟผลลง temp
    out_dir = session_dir(sid)
    res = detect(content, card_id=card_id, out_dir=out_dir)
    result_name = _result_name_from_detect(res)

    result_path = out_dir / result_name
    asyncio.create_task(schedule_cleanup(result_path, delay=TTL_SECONDS))

    payload = _make_card_payload(card_id, sid, result_name, res)
    # refresh timestamp + กัน cache (คงพฤติกรรมเดิม)
    payload["updated_at"] = datetime.utcnow().isoformat()
    payload["detected_image_url"] = f"{payload['detected_image_url']}?v={secrets.token_hex(3)}"

    db.upsert_card(payload)

    if x_callback_url:
        asyncio.create_task(notify_callback(x_callback_url, payload))

    return payload
