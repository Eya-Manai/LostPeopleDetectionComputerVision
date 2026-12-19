
import json
import logging
import smtplib
import socket
import time
from email.message import EmailMessage

import redis
from sqlalchemy import select

from findback_common.bus import STREAM_DETECTIONS, connect
from findback_common.config import get_settings
from findback_common.db import session_scope
from findback_common.orm import Authority, Person

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("notifier")
cfg = get_settings()
GROUP, CONSUMER = "notifiers", f"notifier-{socket.gethostname()}"


def recipient(person_id: int) -> str | None:
    with session_scope() as s:
        row = s.execute(select(Authority.contact_email).join(Person, Person.authority_id == Authority.id)
                        .where(Person.id == person_id)).first()
        return row[0] if row else None


def send(ev: dict, to: str | None):
    subject = f"[FindBack] {ev['person_code']} possibly seen at {ev['camera_name'] or ev['camera_code']}"
    body = (f"Person:   {ev['person_code']} - {ev.get('full_name') or ''} ({ev['category']})\n"
            f"Where:    {ev['camera_code']} - {ev.get('address') or ''} ({ev.get('lat')}, {ev.get('lon')})\n"
            f"When:     {ev['detected_at']}\n"
            f"Score:    {ev['score']} over {ev['hits']} frames\n\n"
            f"STATUS: TO VERIFY - this is an automatic suggestion, not an identification.\n"
            f"Review it in the dashboard before taking any action.\n")
    if not (cfg.smtp_host and to):
        log.info("NOTIFY (no SMTP configured) to=%s\n%s\n%s", to, subject, body)
        return
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, cfg.smtp_from, to
    msg.set_content(body)
    with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=10) as smtp:
        smtp.starttls()
        if cfg.smtp_user:
            smtp.login(cfg.smtp_user, cfg.smtp_password or "")
        smtp.send_message(msg)
    log.info("e-mail sent to %s for detection %s", to, ev["id"])


def main():
    r = connect(cfg.redis_url)
    try:
        r.xgroup_create(STREAM_DETECTIONS, GROUP, id="$", mkstream=True)
    except redis.ResponseError as e:
        if "BUSYGROUP" not in str(e):
            raise
    log.info("waiting for detections...")
    while True:
        try:
            resp = r.xreadgroup(GROUP, CONSUMER, {STREAM_DETECTIONS: ">"}, count=10, block=5000)
        except (redis.ConnectionError, redis.TimeoutError) as e:
            log.warning("redis unavailable (%s), retrying in 3s", e)
            time.sleep(3)
            continue
        for msg_id, fields in (resp[0][1] if resp else []):
            ev = json.loads(fields[b"event"])
            try:
                send(ev, recipient(ev["person_id"]))
                r.xack(STREAM_DETECTIONS, GROUP, msg_id)
            except Exception:
                log.exception("notification failed for %s (will stay pending)", ev.get("id"))


if __name__ == "__main__":
    main()