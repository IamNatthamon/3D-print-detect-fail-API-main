# backend/model.py
from __future__ import annotations

import datetime
import logging
from pathlib import Path
from typing import Dict, Final

import cv2
import numpy as np
import torch
from ultralytics import YOLO
from ultralytics.nn.tasks import DetectionModel  # needed for torch safe globals

from backend.config import MODEL_PATH, CONF_THRESHOLD

# -------------------------------------------------------------------
# Torch deserialization safety for Ultralytics model
# -------------------------------------------------------------------
torch.serialization.add_safe_globals([DetectionModel])

# -------------------------------------------------------------------
# Model is loaded once at import-time (คงพฤติกรรมเดิมไว้)
# -------------------------------------------------------------------
model = YOLO(MODEL_PATH)

# -------------------------------------------------------------------
# Constants & Logger
# -------------------------------------------------------------------
_LOG = logging.getLogger(__name__)

# สีกรอบ: spaghetti=แดง, normal=เขียว (คงตรรกะเดิม)
_RED: Final = (0, 0, 255)
_GREEN: Final = (0, 255, 0)

# เฉพาะคลาสที่สนใจ (คงเดิม)
_TARGET_CLASSES: Final = [0, 2]


def _decode_image(image_bytes: bytes) -> np.ndarray:
    """แปลง bytes → OpenCV BGR image (คงวิธีเดิมไว้)"""
    nparr = np.frombuffer(image_bytes, np.uint8)
    img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    return img


def _draw_box(img: np.ndarray, xyxy: np.ndarray, label: str, conf: float, color: tuple[int, int, int]) -> None:
    """วาดกรอบและฉลากบนภาพ (side-effect เฉพาะกับภาพ)"""
    x1, y1, x2, y2 = map(int, xyxy)
    cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)
    cv2.putText(
        img,
        f"{label} {conf:.2f}",
        (x1, y1 - 5),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.5,
        color,
        1,
    )


def _decide_status(scores: Dict[str, float]) -> str:
    """ตัดสินสถานะตามตรรกะเดิม: spaghetti >= CONF_THRESHOLD → FAIL, ไม่งั้น NORMAL"""
    if scores.get("spaghetti", 0.0) >= CONF_THRESHOLD:
        return "FAIL"
    return "NORMAL"


def detect(image_bytes: bytes, card_id: str, out_dir: Path):
    """
    รัน YOLO บนภาพ, วาดกรอบผลลัพธ์, บันทึกไฟล์ผลลัพธ์ และคืนค่า:
    {
        "result_name": f"{card_id}_latest.jpg",
        "scores": Dict[str, float],
        "status": "FAIL" | "NORMAL",
        "updated_at": <ISO str, UTC>
    }
    หมายเหตุ:
    - คงรูปแบบ/คีย์ของผลลัพธ์เดิมทั้งหมด (ไม่เปลี่ยน schema)
    - ไม่แตะไฟล์โมเดล (MODEL_PATH)
    - ใช้คลาส [0, 2] และ CONF_THRESHOLD เดิม
    """
    # 1) decode ภาพ
    img = _decode_image(image_bytes)

    # 2) run YOLO (คงพฤติกรรมเดิม)
    results = model.predict(img, conf=CONF_THRESHOLD, classes=_TARGET_CLASSES)[0]

    scores: Dict[str, float] = {}
    _LOG.debug("Number of detections: %s", len(results.boxes))

    # 3) วาดกรอบ + สะสมคะแนนสูงสุดต่อคลาส
    for i, box in enumerate(results.boxes):
        xyxy = box.xyxy[0].cpu().numpy().astype(int)  # [x1, y1, x2, y2]
        conf = float(box.conf[0].cpu().numpy())
        cls_id = int(box.cls[0].cpu().numpy())
        label = model.names[cls_id]

        # highest confidence per class
        scores[label] = max(scores.get(label, 0.0), conf)

        _LOG.debug("Box %d: Class=%s, Conf=%.2f, XYXY=%s", i, label, conf, xyxy.tolist())

        # สี: spaghetti (id==2) → แดง, normal (id==0) → เขียว (คงเดิม)
        color = _RED if cls_id == 2 else _GREEN
        _draw_box(img, xyxy, label, conf, color)

    # 4) ตัดสินสถานะตามคะแนน
    status = _decide_status(scores)

    # 5) บันทึกไฟล์ผลลัพธ์ (คงชื่อและโครงสร้างเดิม)
    out_dir.mkdir(parents=True, exist_ok=True)
    result_name = f"{card_id}_latest.jpg"
    result_path = out_dir / result_name
    cv2.imwrite(str(result_path), img)
    _LOG.debug("Saved temp result: %s", result_path)

    # 6) คืนค่าผลลัพธ์ (schema เดิม)
    return {
        "result_name": result_name,  # cards.py will expose via /temp/results/{sid}/{result_name}
        "scores": scores,
        "status": status,
        "updated_at": datetime.datetime.utcnow().isoformat(),
    }
