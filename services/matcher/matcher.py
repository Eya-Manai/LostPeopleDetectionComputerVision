
import json
import logging
import signal
import socket
import time
import uuid
from datetime import datetime, timezone

import redis
from sqlalchemy import text

from findback_common.bus import (CHANNEL_ALERTS, LABELS_KEY, STREAM_DETECTIONS, STREAM_FACES, FaceObservation,
                                 connect)
from findback_common.config import get_settings
from findback_common.db import session_scope
from findback_common.orm import Camera, Detection, Person
from voting import Alert, TrackVoter, Vote, pick_identity

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("matcher")
cfg = get_settings()

GROUP = "matchers"
CONSUMER = f"matcher-{socket.gethostname()}"
MIN_QUALITY = 0.30
_running = True

KNN_SQL = text("""
    SELECT pp.person_id, 1 - (pp.embedding <=> CAST(:emb AS vector)) AS sim, pp.id AS photo_id
    FROM person_photos pp
    JOIN persons p ON p.id = pp.person_id
    WHERE p.status = 'active'
      AND (p.valid_until IS NULL OR p.valid_until >= CURRENT_DATE)
    ORDER BY pp.embedding <=> CAST(:emb AS vector)
    LIMIT 10
""")


def _stop(*_):
    global _running
    _running = False


class Matcher:
    def __init__(self):
        self.r = connect(cfg.redis_url)
        self.voter = TrackVoter(cfg.vote_window_s, cfg.vote_min_hits, cfg.alert_cooldown_s)
        self._cameras: dict[str, int] = {}
        self._people: dict[int, tuple[str, str | None, float]] = {}   # id -> (code, name, cached_at)
        self._alerted: dict[tuple[str, int], int] = {}                 # (camera, track) -> person_id
        self._n = 0
        try:
            self.r.xgroup_create(STREAM_FACES, GROUP, id="0", mkstream=True)
        except redis.ResponseError as e:
            if "BUSYGROUP" not in str(e):
                raise

    def camera_id(self, code: str) -> int | None:
        if code not in self._cameras:
            with session_scope() as s:
                cam = s.query(Camera).filter_by(camera_code=code).one_or_none()
                if cam is None:
                    return None
                self._cameras[code] = cam.id
        return self._cameras[code]

    def search(self, emb) -> list[tuple[int, float, int]]:
        vec = "[" + ",".join(f"{x:.6f}" for x in emb) + "]"
        with session_scope() as s:
            return [(r.person_id, float(r.sim), r.photo_id) for r in s.execute(KNN_SQL, {"emb": vec})]

    def person(self, pid: int) -> tuple[str, str | None]:
        cached = self._people.get(pid)
        if cached is None or time.time() - cached[2] > 60:
            with session_scope() as s:
                p = s.get(Person, pid)
                cached = (p.person_code, p.full_name, time.time()) if p else (f"#{pid}", None, time.time())
            self._people[pid] = cached
        return cached[0], cached[1]

    def label(self, obs: FaceObservation, pid: int, sim: float, state: str) -> None:
        """Tell the camera worker who this face track is, so the live view can draw the name."""
        code, name = self.person(pid)
        key = LABELS_KEY.format(obs.camera_code)
        try:
            self.r.hset(key, str(obs.track_id), json.dumps(
                {"state": state, "person_id": pid, "person_code": code, "name": name, "sim": round(sim, 3)}))
            self.r.expire(key, 15)
        except redis.RedisError:
            pass

    def handle(self, obs: FaceObservation) -> Alert | None:
        if obs.quality < MIN_QUALITY:
            return None
        winner = pick_identity(self.search(obs.embedding), cfg.match_threshold)
        if winner is None:
            return None
        pid, sim, photo_id = winner
        log.debug("cam=%s track=%d -> person %d sim=%.3f", obs.camera_code, obs.track_id, pid, sim)
        alert = self.voter.add(obs.camera_code, obs.track_id,
                               Vote(ts=obs.ts, person_id=pid, sim=sim, payload=(obs, photo_id)))
        track = (obs.camera_code, obs.track_id)
        if alert:
            self._alerted[track] = pid
            if len(self._alerted) > 5000:
                self._alerted.clear()
        self.label(obs, pid, sim, "alert" if self._alerted.get(track) == pid else "match")
        return alert

    def record(self, alert: Alert) -> None:
        obs, photo_id = alert.best.payload
        cam_id = self.camera_id(alert.camera_code)
        if cam_id is None:
            log.warning("unknown camera %s - add it in the dashboard first", alert.camera_code)
            return
        det_id = uuid.uuid4()
        when = datetime.fromtimestamp(alert.ts, tz=timezone.utc)
        rel_dir = f"snapshots/{when:%Y-%m-%d}"
        (cfg.data_dir / rel_dir).mkdir(parents=True, exist_ok=True)
        snap, crop = f"{rel_dir}/{det_id}_frame.jpg", f"{rel_dir}/{det_id}_face.jpg"
        (cfg.data_dir / snap).write_bytes(obs.frame_jpg)
        (cfg.data_dir / crop).write_bytes(obs.crop_jpg)

        with session_scope() as s:
            s.add(Detection(id=det_id, person_id=alert.person_id, camera_id=cam_id, best_photo_id=photo_id,
                            track_id=alert.track_id, score=round(alert.mean_sim, 4), hits=alert.hits,
                            snapshot_path=snap, face_crop_path=crop, detected_at=when,
                            bbox={"x1": obs.bbox[0], "y1": obs.bbox[1], "x2": obs.bbox[2], "y2": obs.bbox[3]}))
            person = s.get(Person, alert.person_id)
            cam = s.get(Camera, cam_id)
            event = {
                "id": str(det_id), "person_id": person.id, "person_code": person.person_code,
                "full_name": person.full_name, "category": person.category,
                "camera_code": cam.camera_code, "camera_name": cam.name, "address": cam.address,
                "lat": cam.lat, "lon": cam.lon, "score": round(alert.mean_sim, 4), "hits": alert.hits,
                "detected_at": when.isoformat(), "snapshot_path": snap, "face_crop_path": crop,
                "status": "to_verify",
            }
        self.r.xadd(STREAM_DETECTIONS, {"event": json.dumps(event)}, maxlen=10000, approximate=True)
        self.r.publish(CHANNEL_ALERTS, json.dumps(event))
        log.info("ALERT %s (%s) at %s [%s] score=%.3f hits=%d", event["person_code"], event["full_name"],
                 event["camera_code"], event["detected_at"], alert.mean_sim, alert.hits)

    def run(self):
        log.info("consumer %s waiting on stream '%s'", CONSUMER, STREAM_FACES)
        last_id = "0"      # first re-process our own un-acknowledged messages (crash recovery)
        while _running:
            try:
                resp = self.r.xreadgroup(GROUP, CONSUMER, {STREAM_FACES: last_id}, count=32, block=2000)
            except (redis.ConnectionError, redis.TimeoutError) as e:
                log.warning("redis unavailable (%s), retrying in 3s", e)
                time.sleep(3)
                continue
            if not resp or not resp[0][1]:
                if last_id == "0":
                    last_id = ">"   # pending list drained -> switch to new messages
                continue
            for msg_id, fields in resp[0][1]:
                try:
                    obs = FaceObservation.from_fields(fields)
                    alert = self.handle(obs)
                    if alert:
                        self.record(alert)
                    self._n += 1
                    if self._n % 500 == 0:
                        self.voter.gc(obs.ts)
                except Exception:
                    log.exception("failed on message %s", msg_id)
                finally:
                    self.r.xack(STREAM_FACES, GROUP, msg_id)


if __name__ == "__main__":
    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)
    Matcher().run()