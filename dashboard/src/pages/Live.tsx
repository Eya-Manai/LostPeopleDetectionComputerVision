import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useCallback, useEffect, useState } from "react";
import { MapContainer, Marker, TileLayer } from "react-leaflet";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, Camera, Detection, fileUrl } from "../api";
import { useAlertCenter, useOnAlert } from "../components/AlertCenter";
import { timeAgo } from "../components/DetectionCard";
import Icon from "../components/Icon";
import LiveFeed from "../components/LiveFeed";
import { useTheme } from "../theme";
import { ATTRIBUTION, LABELS, TILES } from "./Map";

/** /live = video wall of every active camera.  /live/CAM02 = one camera + what was seen there. */
export default function Live() {
  const { code } = useParams();
  const [cams, setCams] = useState<Camera[] | null>(null);

  useEffect(() => {
    const load = () => api.cameras().then((cs) => setCams(cs.filter((c) => c.active)));
    load();
    const t = window.setInterval(load, 10000);
    return () => window.clearInterval(t);
  }, []);

  if (cams === null) return <div className="skeleton" style={{ height: 400 }} />;
  if (code) {
    const cam = cams.find((c) => c.camera_code === code);
    return cam ? <CameraView cam={cam} cams={cams} /> : (
      <div className="empty"><Icon name="video" size={34} /><b>Camera {code} not found</b><Link to="/live">Back to all cameras</Link></div>
    );
  }
  return <Wall cams={cams} />;
}

const LAYOUTS = [{ k: "auto", label: "Auto" }, { k: "2", label: "2×2" }, { k: "3", label: "3×3" }, { k: "4", label: "4×4" }];

function Legend() {
  return (
    <div className="legend">
      <span><i className="sw person" />person</span>
      <span><i className="sw unknown" />face, not on watch-list</span>
      <span><i className="sw match" />possible match (confirming over several frames)</span>
      <span><i className="sw alert" />ALERT</span>
    </div>
  );
}

function Wall({ cams }: { cams: Camera[] }) {
  const navigate = useNavigate();
  const { isAlerting } = useAlertCenter();
  const [layout, setLayout] = useState(localStorage.getItem("wall-layout") ?? "auto");
  const [onlyOnline, setOnlyOnline] = useState(false);
  const shown = cams.filter((c) => !onlyOnline || c.online);
  const online = cams.filter((c) => c.online).length;
  const pick = (k: string) => { setLayout(k); localStorage.setItem("wall-layout", k); };
  // more tiles = fewer frames each: keeps the browser and the network smooth
  const fps = shown.length <= 4 ? 15 : shown.length <= 9 ? 10 : 6;

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Live cameras</h1>
          <p>{online} of {cams.length} cameras streaming · click a camera to open it</p>
        </div>
        <div className="actions">
          <label className="pill" style={{ cursor: "pointer" }}>
            <input type="checkbox" checked={onlyOnline} onChange={(e) => setOnlyOnline(e.target.checked)} /> Online only
          </label>
          <div className="seg">
            {LAYOUTS.map((l) => <button key={l.k} className={layout === l.k ? "active" : ""} onClick={() => pick(l.k)}>{l.label}</button>)}
          </div>
        </div>
      </div>
      {shown.length === 0 ? (
        <div className="empty"><Icon name="video" size={34} /><b>No camera to show</b>
          Add one on the <Link to="/cameras">Cameras</Link> page, then run <code>npm run cameras</code>.</div>
      ) : (
        <div className={`wall ${layout === "auto" ? "auto" : ""}`} style={{ ["--cols" as string]: layout }}>
          {shown.map((c) => (
            <LiveFeed key={c.id} code={c.camera_code} name={c.name} compact fps={fps}
                      alerting={isAlerting(c.camera_code)} onClick={() => navigate(`/live/${c.camera_code}`)} />
          ))}
        </div>
      )}
      <div style={{ marginTop: 16 }}><Legend /></div>
    </>
  );
}

function CameraView({ cam, cams }: { cam: Camera; cams: Camera[] }) {
  const navigate = useNavigate();
  const { isAlerting } = useAlertCenter();
  const [dets, setDets] = useState<Detection[] | null>(null);

  const load = useCallback(() => api.detections(`?camera_id=${cam.id}&limit=30`).then(setDets), [cam.id]);
  useEffect(() => { setDets(null); load(); }, [load]);
  useOnAlert((a) => { if (a.camera_code === cam.camera_code) load(); });

  const i = cams.findIndex((c) => c.id === cam.id);
  const go = useCallback((d: number) => navigate(`/live/${cams[(i + d + cams.length) % cams.length].camera_code}`), [cams, i, navigate]);
  useEffect(() => {                          // ← → switch camera, Esc back to the wall
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).tagName === "INPUT") return;
      if (e.key === "ArrowLeft") go(-1);
      if (e.key === "ArrowRight") go(1);
      if (e.key === "Escape" && !document.fullscreenElement) navigate("/live");
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [go, navigate]);

  return (
    <>
      <div className="page-head">
        <div>
          <Link to="/live" className="muted small"><Icon name="left" size={13} className="inline" /> All cameras</Link>
          <h1 style={{ marginTop: 6 }}>{cam.camera_code} · {cam.name}</h1>
          <p>{cam.address ?? "No address"}</p>
        </div>
        <div className="actions">
          <span className={`chip ${cam.online ? "online" : "offline"}`}>{cam.online ? "streaming" : "offline"}</span>
          <button className="secondary" onClick={() => go(-1)} title="Previous camera (←)"><Icon name="left" /></button>
          <button className="secondary" onClick={() => go(1)} title="Next camera (→)"><Icon name="right" /></button>
        </div>
      </div>
      <div className="camera-view">
        <div>
          <LiveFeed code={cam.camera_code} name={cam.name} fps={15} alerting={isAlerting(cam.camera_code)} fullscreenButton />
          <div style={{ marginTop: 12 }}><Legend /></div>
        </div>
        <aside className="side-panel">
          <div className="card">
            <div className="card-head"><h3>Camera</h3><span className="spacer" /><Link to="/map" className="small">Open map →</Link></div>
            {cam.lat != null && cam.lon != null && <MiniMap cam={cam} />}
            <dl className="facts" style={{ marginTop: 0 }}>
              <dt><Icon name="pin" size={13} />GPS</dt>
              <dd>{cam.lat != null ? <Link to="/map">{cam.lat.toFixed(4)}, {cam.lon?.toFixed(4)}</Link> : "not placed"}</dd>
              <dt><Icon name="video" size={13} />Source</dt><dd><code>{cam.source_url}</code></dd>
            </dl>
          </div>
          <div className="card">
            <div className="card-head"><h3>Seen at this camera</h3><span className="spacer" /><span className="muted small">{dets?.length ?? ""}</span></div>
            {dets === null && <div className="skeleton" style={{ height: 120 }} />}
            {dets?.length === 0 && <p className="muted small">Nobody from the watch-list has been seen here yet.</p>}
            <ul className="sightings">
              {dets?.map((d) => (
                <li key={d.id}>
                  {d.face_crop_path ? <img className="thumb" src={fileUrl(d.face_crop_path)} alt="" /> : <span className="thumb empty" />}
                  <div style={{ minWidth: 0 }}>
                    <Link to={`/persons/${d.person_id}`}><b>{d.full_name ?? d.person_code}</b></Link>
                    <div className="muted small">{timeAgo(d.detected_at)} · {(d.score * 100).toFixed(0)}%</div>
                  </div>
                  <span className={`chip ${d.status}`}>{d.status.replace("_", " ")}</span>
                </li>
              ))}
            </ul>
          </div>
          <p className="muted small">Keyboard: ← → other cameras · Esc back to the wall</p>
        </aside>
      </div>
    </>
  );
}

/** Where this camera is: small map under the camera details. */
function MiniMap({ cam }: { cam: Camera }) {
  const [theme] = useTheme();
  const icon = L.divIcon({ className: "", iconSize: [0, 0],
    html: `<div class="cam-pin ${cam.online ? "online" : ""}"><span>${cam.camera_code}</span></div>` });
  return (
    <MapContainer key={`${cam.id}-${cam.lat}-${cam.lon}`} center={[cam.lat!, cam.lon!]} zoom={15} className="mini-map"
                  scrollWheelZoom={false} attributionControl={false}>
      <TileLayer key={theme} attribution={ATTRIBUTION} url={TILES[theme]} />
      {LABELS[theme] && <TileLayer key={`l-${theme}`} url={LABELS[theme]!} />}
      <Marker position={[cam.lat!, cam.lon!]} icon={icon} />
    </MapContainer>
  );
}
