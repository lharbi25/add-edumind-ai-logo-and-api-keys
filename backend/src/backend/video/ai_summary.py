"""AI-assisted summaries of structured video indicators.

Only structured detections (type, time, confidence, metadata) are sent to the
LLM — never frames and never student identities. The deterministic summary is
always available and is also the fallback when a provider is unavailable.
"""
import json
import re
import uuid
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from backend.llm.client import llm_client
from backend.llm.config import llm_config
from backend.models_knowledge import VideoAsset, VideoEvidence


def _rows(
    db: Session,
    video_id: Optional[uuid.UUID],
    session_id: Optional[uuid.UUID],
) -> List[VideoEvidence]:
    query = db.query(VideoEvidence)
    if video_id is not None:
        query = query.filter(VideoEvidence.video_id == video_id)
    if session_id is not None:
        query = query.join(VideoAsset, VideoAsset.id == VideoEvidence.video_id).filter(
            VideoAsset.session_id == session_id
        )
    return query.order_by(VideoEvidence.timestamp_seconds).limit(500).all()


def _risk_level(counts: Counter) -> str:
    total = sum(counts.values())
    if counts.get("second_presence", 0) >= 3 or total >= 10:
        return "high"
    if total >= 3:
        return "medium"
    return "low"


def _deterministic(rows: List[VideoEvidence], scope: Dict[str, str]) -> Dict[str, Any]:
    counts = Counter(row.detector for row in rows)
    risk = _risk_level(counts)
    findings = []
    for detector, count in counts.most_common():
        timestamps = [row.timestamp_label for row in rows if row.detector == detector]
        findings.append(
            {
                "indicator": detector,
                "count": count,
                "first_seen": timestamps[0] if timestamps else None,
                "last_seen": timestamps[-1] if timestamps else None,
            }
        )
    timeline = [
        {
            "timestamp": row.timestamp_label,
            "seconds": row.timestamp_seconds,
            "indicator": row.detector,
            "confidence": row.confidence,
            "source": (row.metadata_json or {}).get("source", "opencv"),
            "object": (row.metadata_json or {}).get("object_class"),
        }
        for row in rows[:100]
    ]
    summary = (
        f"{len(rows)} indice(s) non biométrique(s) sur {len(counts)} catégorie(s). "
        "Ces signaux orientent la revue humaine et ne constituent aucune preuve "
        "de fraude ni aucun verdict automatique."
    )
    return {
        **scope,
        "summary": summary,
        "risk_level": risk,
        "counts": dict(counts),
        "key_findings": findings,
        "timeline": timeline,
        "recommendations": [
            "Comparer les horodatages avec le déroulé de l'examen.",
            "Visionner les extraits correspondants avant toute conclusion.",
            "Consigner une décision humaine motivée; aucune sanction automatique.",
        ],
        "privacy": (
            "Résumé agrégé à partir d'indices non biométriques, sans image "
            "transmise au modèle et sans identité d'étudiant."
        ),
        "provider": "offline",
        "fallback": True,
        "event_count": len(rows),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def _prompt(rows: List[VideoEvidence], scope: Dict[str, str]) -> str:
    payload = {
        "scope": scope,
        "indicators": [
            {
                "timestamp": row.timestamp_label,
                "type": row.detector,
                "confidence": row.confidence,
                "metadata": {
                    "source": (row.metadata_json or {}).get("source"),
                    "object_class": (row.metadata_json or {}).get("object_class"),
                },
            }
            for row in rows[:120]
        ],
    }
    return (
        "Tu es l'agent de synthèse de surveillance d'EduMind AI. "
        "Analyse uniquement les indices structurés ci-dessous. "
        "Ne conclus jamais à une fraude, ne cible aucune personne, "
        "et rappelle que la décision est humaine. "
        "Réponds en JSON avec les clés: summary (français), risk_level "
        "(low|medium|high), key_findings (liste), recommendations (liste).\n"
        + json.dumps(payload, ensure_ascii=False)
    )


def _parse_llm_content(content: str) -> Optional[dict]:
    if not content:
        return None
    cleaned = content.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?", "", cleaned).strip()
        cleaned = re.sub(r"```$", "", cleaned).strip()
    try:
        parsed = json.loads(cleaned)
    except (ValueError, TypeError):
        return None
    return parsed if isinstance(parsed, dict) else None


def build_event_summary(
    db: Session,
    video_id: Optional[uuid.UUID] = None,
    session_id: Optional[uuid.UUID] = None,
) -> Dict[str, Any]:
    if video_id is not None:
        asset = db.get(VideoAsset, video_id)
        if asset is None or asset.archived_at is not None:
            raise ValueError("video_not_found")
        scope = {"video_id": str(video_id), "session_id": str(asset.session_id)}
    elif session_id is not None:
        scope = {"session_id": str(session_id)}
    else:
        raise ValueError("scope_required")

    rows = _rows(db, video_id, session_id)
    result = _deterministic(rows, scope)
    if not rows or llm_config.is_offline():
        return result

    try:
        response = llm_client.generate(
            _prompt(rows, scope),
            schema_hint="summary, risk_level, key_findings, recommendations",
            use_cache=False,
        )
        parsed = _parse_llm_content(response.get("content", ""))
        if parsed:
            result["summary"] = str(parsed.get("summary") or result["summary"])
            if parsed.get("risk_level") in {"low", "medium", "high"}:
                result["risk_level"] = parsed["risk_level"]
            if isinstance(parsed.get("key_findings"), list):
                result["key_findings"] = parsed["key_findings"]
            if isinstance(parsed.get("recommendations"), list):
                result["recommendations"] = parsed["recommendations"]
            result["provider"] = response.get("provider", llm_config.mode)
            result["fallback"] = False
        else:
            result["provider_error"] = "invalid_json_response"
    except Exception as exc:  # noqa: BLE001 - summary must never break the API
        result["provider_error"] = str(exc)[:300]
    return result
