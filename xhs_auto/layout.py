"""Title layout - where each headline gets drawn, for any panel style.

The first version of this skill hard-coded a two-panel ("dual") layout because
it was built around one food note. That only works for notes that happen to be
comparisons. Layout is now a per-run choice, and both compose_titles.py and
panel_check.py read the anchors from here so they can never disagree.

titles.json accepts two shapes:

    [{"top": "...", "bottom": "..."}]                      -> legacy, means "dual"
    {"layout": "dual",   "items": [{"top": "...", "bottom": "..."}]}
    {"layout": "single", "items": [{"text": "...", "at": "top"}]}

Unknown/absent layout falls back to "dual" so existing runs keep working.
"""

from __future__ import annotations

import json
from pathlib import Path

DUAL = "dual"
SINGLE = "single"
MODES = (DUAL, SINGLE)

# Vertical anchor of the headline, as a fraction of image height.
TOP_ANCHOR = 0.070
BOTTOM_OFFSET = 0.058  # dual: measured from the divider, not from the top
SINGLE_ANCHORS = {"top": 0.070, "center": 0.500, "bottom": 0.900}
BAND_HALF_HEIGHT = 0.040


def load_layout(run_dir: Path) -> tuple[str, list[dict]]:
    """Return (mode, items). Missing file -> (DUAL, [])."""
    path = Path(run_dir) / "titles.json"
    if not path.is_file():
        return DUAL, []

    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, list):
        return DUAL, payload

    mode = str(payload.get("layout") or DUAL).strip().lower()
    if mode not in MODES:
        mode = DUAL
    items = payload.get("items") or []
    return mode, [item for item in items if isinstance(item, dict)]


def title_anchors(mode: str, entry: dict, divider_at: float) -> list[tuple[str, float]]:
    """[(text, center_ratio)] for one image, in draw order.

    `divider_at` is only used by the dual layout; pass 0.5 for single.
    """
    if mode == SINGLE:
        text = str(entry.get("text") or entry.get("top") or "")
        at = str(entry.get("at") or "top").strip().lower()
        return [(text, SINGLE_ANCHORS.get(at, TOP_ANCHOR))]

    return [
        (str(entry.get("top") or ""), TOP_ANCHOR),
        (str(entry.get("bottom") or ""), divider_at + BOTTOM_OFFSET),
    ]
