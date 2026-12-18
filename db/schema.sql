CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS authorities (
    id            SERIAL PRIMARY KEY,
    name          TEXT NOT NULL UNIQUE,
    contact_email TEXT,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS users (
    id            SERIAL PRIMARY KEY,
    authority_id  INT REFERENCES authorities(id) ON DELETE CASCADE,
    email         TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('admin','operator','viewer')),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS persons (
    id              SERIAL PRIMARY KEY,
    authority_id    INT REFERENCES authorities(id) ON DELETE SET NULL,
    person_code     TEXT UNIQUE NOT NULL,          -- e.g. LOST-0001, WANTED-0002
    category        TEXT NOT NULL DEFAULT 'missing'
        CHECK (category IN ('missing','wanted')),
    full_name       TEXT,
    birth_year      INT,
    reason          TEXT,
    last_seen_place TEXT,
    notes           TEXT,
    consent_path    TEXT,                          -- consents/<code>.pdf
    status          TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active','found','closed')),
    valid_until     DATE,                          -- stop searching after this date
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS person_photos (
    id         SERIAL PRIMARY KEY,
    person_id  INT NOT NULL REFERENCES persons(id) ON DELETE CASCADE,
    file_path  TEXT NOT NULL,
    sha256     TEXT NOT NULL,
    embedding  vector(512) NOT NULL,               -- SFace = 512 numbers
    quality    REAL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (person_id, sha256)
);

CREATE INDEX IF NOT EXISTS idx_photos_person ON person_photos(person_id);
CREATE INDEX IF NOT EXISTS idx_photos_embedding
    ON person_photos USING hnsw (embedding vector_cosine_ops);

CREATE TABLE IF NOT EXISTS cameras (
    id           SERIAL PRIMARY KEY,
    camera_code  TEXT UNIQUE NOT NULL,
    name         TEXT,
    address      TEXT,
    lat          DOUBLE PRECISION,
    lon          DOUBLE PRECISION,
    source_url   TEXT,
    active       BOOLEAN NOT NULL DEFAULT TRUE,
    last_seen_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS detections (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    person_id      INT NOT NULL REFERENCES persons(id) ON DELETE CASCADE,
    camera_id      INT NOT NULL REFERENCES cameras(id),
    best_photo_id  INT REFERENCES person_photos(id) ON DELETE SET NULL,
    track_id       INT,
    score          REAL NOT NULL,
    hits           INT NOT NULL DEFAULT 1,
    snapshot_path  TEXT NOT NULL,
    face_crop_path TEXT,
    bbox           JSONB,
    detected_at    TIMESTAMPTZ NOT NULL,
    status         TEXT NOT NULL DEFAULT 'to_verify'
        CHECK (status IN ('to_verify','confirmed','rejected')),
    reviewed_by    INT REFERENCES users(id),
    reviewed_at    TIMESTAMPTZ,
    review_note    TEXT,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_det_status ON detections(status, detected_at DESC);
CREATE INDEX IF NOT EXISTS idx_det_person ON detections(person_id);
CREATE INDEX IF NOT EXISTS idx_det_camera ON detections(camera_id, detected_at DESC);

CREATE TABLE IF NOT EXISTS audit_log (
    id         BIGSERIAL PRIMARY KEY,
    user_id    INT REFERENCES users(id),
    action     TEXT NOT NULL,
    entity     TEXT,
    entity_id  TEXT,
    details    JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_audit_time ON audit_log(created_at DESC);

-- seed data
INSERT INTO authorities(name, contact_email)
VALUES ('Demo Authority', 'alerts@example.org')
ON CONFLICT (name) DO NOTHING;

INSERT INTO cameras(camera_code, name, address, lat, lon, source_url) VALUES
 ('CAM01', 'Webcam / laptop',       'Tunis, Tunisia',         36.8065, 10.1815, '0'),
 ('CAM02', 'Recorded video - hall', 'Avenue Habib Bourguiba', 36.7992, 10.1802, '/data/videos/raw/hall.mp4'),
 ('CAM03', 'Phone as IP camera',    'Campus entrance',        36.8380, 10.1490, 'http://192.168.1.20:8080/video')
ON CONFLICT (camera_code) DO NOTHING;