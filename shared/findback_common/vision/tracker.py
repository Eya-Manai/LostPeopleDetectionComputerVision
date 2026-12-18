"""Minimal IoU tracker.

Gives each face a stable `track_id` across frames so the matcher can VOTE over
several frames of the same person instead of trusting a single frame.
(Upgrade path: ByteTrack / DeepSORT; the interface stays the same.)
"""
from dataclasses import dataclass

from .types import BBox


def iou(a: BBox, b: BBox) -> float:
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, x2 - x1) * max(0, y2 - y1)
    if inter == 0:
        return 0.0
    area_a = (a[2] - a[0]) * (a[3] - a[1])
    area_b = (b[2] - b[0]) * (b[3] - b[1])
    return inter / float(area_a + area_b - inter)


@dataclass
class _Track:
    track_id: int
    bbox: BBox
    last_ts: float


class IoUTracker:
    def __init__(self, iou_threshold: float = 0.3, max_age_s: float = 1.5):
        self.iou_threshold = iou_threshold
        self.max_age_s = max_age_s
        self._tracks: list[_Track] = []
        self._next_id = 1

    def update(self, boxes: list[BBox], ts: float) -> list[int]:
        """Returns one track_id per input box (same order)."""
        self._tracks = [t for t in self._tracks if ts - t.last_ts <= self.max_age_s]

        # greedy matching, best IoU first
        pairs = sorted(
            ((iou(b, t.bbox), bi, ti) for bi, b in enumerate(boxes) for ti, t in enumerate(self._tracks)),
            reverse=True,
        )
        ids: list[int | None] = [None] * len(boxes)
        used_tracks: set[int] = set()
        for score, bi, ti in pairs:
            if score < self.iou_threshold:
                break
            if ids[bi] is not None or ti in used_tracks:
                continue
            ids[bi] = self._tracks[ti].track_id
            self._tracks[ti].bbox, self._tracks[ti].last_ts = boxes[bi], ts
            used_tracks.add(ti)

        for bi, b in enumerate(boxes):
            if ids[bi] is None:
                ids[bi] = self._next_id
                self._tracks.append(_Track(self._next_id, b, ts))
                self._next_id += 1
        return ids  # type: ignore[return-value]