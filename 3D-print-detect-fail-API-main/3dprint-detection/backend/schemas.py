# backend/schemas.py
from __future__ import annotations

from typing import Dict, Optional

from pydantic import BaseModel, Field

# Intention-revealing type alias สำหรับคะแนนความมั่นใจของแต่ละ label
ScoreMap = Dict[str, float]

__all__ = ["Card"]


class Card(BaseModel):
    """
    API schema สำหรับผลลัพธ์การตรวจจับงานพิมพ์ 3D (ใช้ใน UI เป็น 'การ์ด' หนึ่งใบ)
    หมายเหตุ: คงชนิดข้อมูลเดิมทั้งหมดตามระบบปัจจุบัน เพื่อไม่ให้ breaking change
    """

    card_id: str = Field(
        ...,
        description="รหัสอ้างอิงของการ์ด (unique identifier)"
    )
    detected_image_url: str = Field(
        ...,
        description="URL ของภาพผลลัพธ์ที่ถูกวาดกรอบ/annotated แล้ว"
    )
    status: str = Field(
        ...,
        description="สถานะปัจจุบันของงานพิมพ์/การตรวจจับ (คงไว้เป็นข้อความอิสระ)"
    )
    scores: Optional[ScoreMap] = Field(
        None,
        description="คะแนนความมั่นใจรายคลาส เช่น {'ok': 0.92, 'fail': 0.08} (อาจไม่มีได้)"
    )
    updated_at: str = Field(
        ...,
        description="เวลาที่อัปเดตล่าสุดในรูปแบบสตริง (เช่น ISO8601) — คงเป็น str ตามระบบเดิม"
    )
    model: str = Field(
        ...,
        description="ชื่อ/รุ่นของโมเดลที่ใช้ในการตรวจจับ"
    )
