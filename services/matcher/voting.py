"""Temporal voting: the core of "robust" in this project.

A single frame can produce a false match (blur, lighting, a look-alike).
We only raise an alert when, for the SAME track (same physical face moving in
the video), at least K frames inside a W-second window match the SAME person.
Then a cooldown prevents 50 alerts for one person standing in front of a camera.

Pure Python, no I/O  ->  easy to unit-test.
"""
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Vote:
    ts: float
    person_id: int
    sim: float
    payload: Any = None     # whatever the caller wants back (frame, crop, bbox...)


@dataclass
class Alert:
    person_id: int
    camera_code: str
    track_id: int
    ts: float               # time of the best frame
    mean_sim: float
    hits: int
    best: Vote = field(repr=False)


class TrackVoter:
    def __init__(self, window_s: float = 3.0, min_hits: int = 3, cooldown_s: float = 60.0):
        self.window_s, self.min_hits, self.cooldown_s = window_s, min_hits, cooldown_s
        self._votes: dict[tuple[str, int], deque[Vote]] = defaultdict(deque)
        self._last_alert: dict[tuple[int, str], float] = {}

    def add(self, camera_code: str, track_id: int, vote: Vote) -> Alert | None:
        key = (camera_code, track_id)
        q = self._votes[key]
        q.append(vote)
        while q and vote.ts - q[0].ts > self.window_s:
            q.popleft()

        same = [v for v in q if v.person_id == vote.person_id]
        if len(same) < self.min_hits:
            return None

        ck = (vote.person_id, camera_code)
        if vote.ts - self._last_alert.get(ck, float("-inf")) < self.cooldown_s:
            return None
        self._last_alert[ck] = vote.ts

        best = max(same, key=lambda v: v.sim)
        alert = Alert(person_id=vote.person_id, camera_code=camera_code, track_id=track_id,
                      ts=best.ts, mean_sim=sum(v.sim for v in same) / len(same),
                      hits=len(same), best=best)
        q.clear()
        return alert

    def gc(self, now_ts: float) -> None:
        """Forget tracks that have not been updated for a while (memory bound)."""
        for k in [k for k, q in self._votes.items() if not q or now_ts - q[-1].ts > 10 * self.window_s]:
            del self._votes[k]


def pick_identity(candidates: list[tuple[int, float, int]], threshold: float,
                  margin: float = 0.03) -> tuple[int, float, int] | None:
    """candidates: (person_id, similarity, photo_id) sorted by similarity desc,
    possibly several photos per person.  Returns the winner or None when:
      * best similarity < threshold                       (unknown face)
      * 2nd-best DIFFERENT person is within `margin`      (ambiguous -> do not guess)
    """
    best_per_person: dict[int, tuple[int, float, int]] = {}
    for pid, sim, photo in candidates:
        if pid not in best_per_person or sim > best_per_person[pid][1]:
            best_per_person[pid] = (pid, sim, photo)
    ranked = sorted(best_per_person.values(), key=lambda c: c[1], reverse=True)
    if not ranked or ranked[0][1] < threshold:
        return None
    if len(ranked) > 1 and ranked[0][1] - ranked[1][1] < margin:
        return None
    return ranked[0]