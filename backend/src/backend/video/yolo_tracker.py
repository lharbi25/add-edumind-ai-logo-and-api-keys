"""Optional YOLO + ByteTrack object tracking for exam-video analysis.

The tracker is optional on purpose: the demo must keep working on a machine
without model weights or the `ultralytics` package. When unavailable, the
OpenCV detectors in `detectors.py` remain the fallback and the API reports
`cv_backend: "opencv"`.
"""
import os
from typing import Any, List, Optional

PERSON_CLASS = 0
PHONE_CLASS = 67
BOOK_CLASS = 73

TRACKED_CLASSES = {
    PHONE_CLASS: "phone",
    BOOK_CLASS: "book",
}


class ObjectTracker:
    """Thin wrapper around Ultralytics YOLO tracking (ByteTrack)."""

    def __init__(self, enabled: Optional[bool] = None) -> None:
        self.available = False
        self.error: Optional[str] = None
        self.model = None
        backend = os.environ.get("EDUMIND_CV_BACKEND", "auto").lower()
        if enabled is False or backend == "opencv":
            return
        if enabled is None and backend == "auto":
            enabled = True
        if not enabled:
            return
        try:
            from ultralytics import YOLO

            model_path = os.environ.get("EDUMIND_YOLO_MODEL", "yolov8n.pt")
            self.model = YOLO(model_path)
            self.available = True
        except Exception as exc:  # noqa: BLE001 - optional dependency/model
            self.error = str(exc)[:300]

    def track(self, frame) -> List[dict[str, Any]]:
        """Return tracked boxes with class names and ByteTrack ids."""
        if not self.available or self.model is None:
            return []
        confidence = float(os.environ.get("EDUMIND_YOLO_CONFIDENCE", "0.35"))
        try:
            results = self.model.track(
                source=frame,
                persist=True,
                tracker=os.environ.get("EDUMIND_YOLO_TRACKER", "bytetrack.yaml"),
                verbose=False,
                conf=confidence,
            )
        except Exception as exc:  # noqa: BLE001 - degrade to OpenCV
            self.error = str(exc)[:300]
            self.available = False
            return []

        detections: List[dict[str, Any]] = []
        for result in results or []:
            boxes = getattr(result, "boxes", None)
            if boxes is None:
                continue
            names = getattr(result, "names", {}) or {}
            for box in boxes:
                try:
                    cls_id = int(box.cls[0].item())
                    conf = float(box.conf[0].item())
                    coords = box.xyxy[0].tolist()
                    track_id = (
                        int(box.id[0].item())
                        if getattr(box, "id", None) is not None
                        else None
                    )
                except Exception:  # noqa: BLE001 - malformed box
                    continue
                detections.append(
                    {
                        "class_id": cls_id,
                        "class_name": names.get(cls_id, str(cls_id)),
                        "confidence": round(conf, 3),
                        "bbox": [int(value) for value in coords],
                        "track_id": track_id,
                    }
                )
        return detections
