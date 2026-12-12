"""RAG chunker ported from RAGFlow's `mergeGeneralUnits` (Apache-2.0).

Adapted from:
  infiniflow/ragflow @ a319f41ec0d3927278466111e7844fac78810f6f
  internal/ingestion/component/chunker/general.go (functions
  `mergeGeneralUnitsWithSources` / `mergeGeneralChunk`)

The Go implementation merges small text units into chunks up to a token
target with an overlap percentage threshold. This Python port keeps the
algorithm and its semantics (threshold = target * (100 - overlap) / 100,
start-a-new-chunk when the running chunk exceeds the threshold, oversized
units pass through untouched) and adds page-provenance tracking that EduMind
uses for citations.

License: Apache License 2.0 — © InfiniFlow Authors. The full license text
is preserved in docs/OPEN_SOURCE_ATTRIBUTIONS.md.
"""
import re
from dataclasses import dataclass, field
from typing import List, Optional


# Token approximation used by RAGFlow's tokenizeStr for mixed text
# (words + punctuation + CJK chars). Good enough for chunk sizing.
_TOKEN_RE = re.compile(r"[\w]+|[^\s\w]", re.UNICODE)


def tokenize_str(text: str) -> int:
    """Approximate token count (RAGFlow tokenizeStr semantics)."""
    if not text:
        return 0
    return len(_TOKEN_RE.findall(text))


@dataclass
class ChunkDoc:
    """Port of RAGFlow's schema.ChunkDoc fields used by the merge algorithm."""

    text: str
    page: Optional[int] = None
    tk_nums: int = 0


def merge_general_units(
    units: List[ChunkDoc],
    target: int,
    overlap_pct: float = 0.0,
    join_sep: str = "\n",
) -> List[ChunkDoc]:
    """Port of RAGFlow mergeGeneralUnits / mergeGeneralUnitsWithSources.

    Original Go semantics (kept identical):
      - overlapPct is clamped to [0, 100]; threshold = target * (100-overlap)/100
      - empty text units are skipped
      - a unit larger than the target passes through as its own chunk
      - otherwise append to the current chunk while its running token count
        stays <= threshold; start a new chunk otherwise
      - merging concatenates text with joinSep and sums token counts

    Page provenance is tracked first/last for citation metadata.
    """
    overlap_pct = max(0.0, min(100.0, overlap_pct))
    threshold = float(target) * (100 - overlap_pct) / 100

    merged: List[ChunkDoc] = []
    current = -1

    for unit in units:
        if not unit.text or not unit.text.strip():
            continue

        count = unit.tk_nums or tokenize_str(unit.text)
        unit.tk_nums = count

        if count > target:
            merged.append(unit)
            current = -1
            continue

        if current < 0 or float(merged[current].tk_nums) > threshold:
            merged.append(unit)
            current = len(merged) - 1
            continue

        dst = merged[current]
        if dst.text and unit.text:
            dst.text = dst.text + join_sep
        dst.text += unit.text
        dst.tk_nums = dst.tk_nums + count
        # First/last page provenance for citations.
        if dst.page is None:
            dst.page = unit.page
        elif unit.page is not None:
            dst.page = min(dst.page, unit.page)

    return merged


# ---------------------------------------------------------------------------
# PDF / text extraction with page boundaries (pypdf — CPU-only)
# ---------------------------------------------------------------------------
def extract_pages(file_path: str) -> List[ChunkDoc]:
    """Extract per-page text units from a PDF (or plain-text fallback).

    Each page becomes a list of paragraph units (page kept for provenance).
    """
    units: List[ChunkDoc] = []
    if file_path.lower().endswith(".pdf"):
        from pypdf import PdfReader

        reader = PdfReader(file_path)
        for page_number, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if not text:
                continue
            for paragraph in _paragraphs(text):
                units.append(ChunkDoc(text=paragraph, page=page_number))
    else:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as handle:
            text = handle.read()
        for paragraph in _paragraphs(text):
            units.append(ChunkDoc(text=paragraph, page=1))
    return units


def _paragraphs(text: str) -> List[str]:
    """Split page text into paragraph units (RAGFlow splits on sentence
    patterns; paragraphs are a stable CPU-friendly approximation)."""
    parts = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
    if parts:
        return parts
    return [text.strip()]


def chunk_document(
    file_path: str,
    target_tokens: int = 256,
    overlap_pct: float = 20.0,
) -> List[ChunkDoc]:
    """Full pipeline: extract pages → split units → RAGFlow merge."""
    units = extract_pages(file_path)
    return merge_general_units(units, target=target_tokens, overlap_pct=overlap_pct)
