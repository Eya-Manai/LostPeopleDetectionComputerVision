import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { MapContainer, Marker, Polyline, Popup, TileLayer, Tooltip, useMap, useMapEvents } from "react-leaflet";
import { Link, useSearchParams } from "react-router-dom";
import { api, Camera, Detection, Person } from "../api";
import { useAuth } from "../auth";
import { useAlertCenter, useOnAlert } from "../components/AlertCenter";
import { timeAgo } from "../components/DetectionCard";
import Icon from "../components/Icon";
import LiveFeed from "../components/LiveFeed";
import { useTheme } from "../theme";

// Map tiles that work WITHOUT an API key (CARTO now requires one and shows "API KEY REQUIRED").
// light theme: Esri World Street Map · dark theme: Esri Dark Gray Canvas (+ labels layer on top)
const ESRI = "https://server.arcgisonline.com/ArcGIS/rest/services";
export const TILES = {
  light: `${ESRI}/World_Street_Map/MapServer/tile/{z}/{y}/{x}`,
  dark: `${ESRI}/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}`,
};
export const LABELS: Record<"light" | "dark", string | null> = {
  light: null,
  dark: `${ESRI}/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}`,
};
export const ATTRIBUTION = 'Tiles &copy; <a href="https://www.esri.com">Esri</a> — Esri, HERE, Garmin, &copy; OpenStreetMap contributors';

const pin = (c: Camera, sightings: number, alerting: boolean, editing: boolean) => L.divIcon({
  className: "", iconSize: [0, 0],
  html: `<div class="cam-pin ${c.online ? "online" : ""} ${alerting ? "alerting" : ""} ${editing ? "editing" : ""}">
           <span>${c.camera_code}</span>${sightings ? `<em>${sightings}</em>` : ""}</div>`,
});
const stop = (n: number, last: boolean) => L.divIcon({
  className: "", iconSize: [0, 0], html: `<div class="trail-stop ${last ? "last" : ""}">${n}</div>`,
});

function ClickToPlace({ onClick }: { onClick: (lat: number, lon: number) => void }) {
  useMapEvents({ click: (e) => onClick(e.latlng.lat, e.latlng.lng) });
  return null;
}

/** Fly to a point when `target` changes (camera clicked in the panel, person trail selected). */
function FlyTo({ target }: { target: { lat: number; lon: number; zoom?: number; key: number } | null }) {
  const map = useMap();
  useEffect(() => { if (target) map.flyTo([target.lat, target.lon], target.zoom ?? 15, { duration: 0.8 }); }, [target, map]);
  return null;
}

export default function MapPage() {
  const { can } = useAuth();
  const { isAlerting } = useAlertCenter();
  const [theme] = useTheme();
  const [params, setParams] = useSearchParams();
  const [cams, setCams] = useState<Camera[]>([]);
  const [dets, setDets] = useState<Detection[]>([]);
  const [persons, setPersons] = useState<Person[]>([]);
  const personId = params.get("person") ? Number(params.get("person")) : "";
  const [editing, setEditing] = useState(false);
  const [selected, setSelected] = useState<number | null>(null);
  const [fly, setFly] = useState<{ lat: number; lon: number; zoom?: number; key: number } | null>(null);
  const [msg, setMsg] = useState("");
  const markers = useRef(new Map<number, L.Marker>());

  const load = useCallback(() => {
    api.cameras().then(setCams);
    api.detections("?limit=500").then(setDets);
  }, []);
  useEffect(() => {
    load();
    api.persons().then(setPersons);
    const t = window.setInterval(() => api.cameras().then(setCams), 10000);
    return () => window.clearInterval(t);
  }, [load]);
  useOnAlert(load);

  const move = async (c: Camera, lat: number, lon: number) => {
    const updated = { ...c, lat: +lat.toFixed(6), lon: +lon.toFixed(6) };
    setCams((cs) => cs.map((x) => (x.id === c.id ? updated : x)));
    try {
      await api.updateCamera(updated);
      setMsg(`${c.camera_code} saved at ${updated.lat}, ${updated.lon}`);
    } catch (e) {
      setMsg(`Could not move ${c.camera_code}: ${(e as Error).message}`);
      load();
    }
  };

  const located = cams.filter((c) => c.lat != null && c.lon != null);
  const center: [number, number] = located.length ? [located[0].lat!, located[0].lon!] : [36.8065, 10.1815];
  const trail = useMemo(() => personId === "" ? [] :
    dets.filter((d) => d.person_id === personId && d.lat != null && d.lon != null && d.status !== "rejected")
        .sort((a, b) => a.detected_at.localeCompare(b.detected_at)), [dets, personId]);
  const last = trail[trail.length - 1];
  useEffect(() => { if (last) setFly({ lat: last.lat!, lon: last.lon!, zoom: 14, key: Date.now() }); }, [last?.id]); // eslint-disable-line

  const focus = (c: Camera) => {
    if (editing) { setSelected(c.id); return; }
    if (c.lat == null) return;
    setFly({ lat: c.lat, lon: c.lon!, key: Date.now() });
    window.setTimeout(() => markers.current.get(c.id)?.openPopup(), 850);
  };

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Map</h1>
          <p>Where the cameras are, and where each person was last seen.</p>
        </div>
        <div className="actions">
          <select value={personId} onChange={(e) => setParams(e.target.value ? { person: e.target.value } : {})}>
            <option value="">Show the trail of a person…</option>
            {persons.map((p) => <option key={p.id} value={p.id}>{p.full_name ?? p.person_code} ({p.person_code})</option>)}
          </select>
          {can("admin") && (
            <button className={editing ? "success" : "secondary"} onClick={() => { setEditing(!editing); setSelected(null); setMsg(""); }}>
              <Icon name={editing ? "check" : "move"} size={16} />{editing ? "Save & finish" : "Place cameras"}
            </button>
          )}
        </div>
      </div>

      <div className="map-wrap">
        <MapContainer center={center} zoom={12} className={`map ${editing ? "placing" : ""}`}>
          <TileLayer key={theme} attribution={ATTRIBUTION} url={TILES[theme]} />
          {LABELS[theme] && <TileLayer key={`l-${theme}`} url={LABELS[theme]!} />}
          <FlyTo target={fly} />
          {editing && selected != null && (
            <ClickToPlace onClick={(lat, lon) => { const c = cams.find((x) => x.id === selected); if (c) move(c, lat, lon); }} />
          )}
          {located.map((c) => {
            const here = dets.filter((d) => d.camera_id === c.id);
            const pending = here.filter((d) => d.status === "to_verify").length;
            return (
              <Marker key={c.id} position={[c.lat!, c.lon!]} draggable={editing}
                      ref={(m) => { if (m) markers.current.set(c.id, m); }}
                      icon={pin(c, here.length, isAlerting(c.camera_code) || pending > 0, editing)}
                      eventHandlers={{ dragend: (e) => { const p = e.target.getLatLng(); move(c, p.lat, p.lng); } }}>
                {!editing && (
                  <Popup minWidth={380} maxWidth={400}>
                    <LiveFeed code={c.camera_code} name={c.name} compact fps={10} alerting={isAlerting(c.camera_code)} />
                    <div className="popup-info">
                      <div><b>{c.camera_code}</b> · {c.name} <span className="muted">{c.address}</span></div>
                      <div className="muted">{here.length} sightings · {pending} to verify</div>
                      {here.length > 0 && (
                        <ul>{here.slice(0, 3).map((d) => <li key={d.id}>{d.full_name ?? d.person_code} · {timeAgo(d.detected_at)}</li>)}</ul>
                      )}
                      <Link to={`/live/${c.camera_code}`}>Open live view →</Link>
                    </div>
                  </Popup>
                )}
              </Marker>
            );
          })}
          {trail.length > 1 && (
            <Polyline positions={trail.map((d) => [d.lat!, d.lon!] as [number, number])}
                      pathOptions={{ color: "#ef4444", weight: 3, dashArray: "6 8" }} />
          )}
          {trail.map((d, i) => (
            <Marker key={d.id} position={[d.lat!, d.lon!]} icon={stop(i + 1, i === trail.length - 1)} zIndexOffset={1000 + i}>
              <Tooltip direction="top" offset={[16, -30]}>
                #{i + 1} · {d.camera_name ?? d.camera_code}<br />{new Date(d.detected_at).toLocaleString()}
              </Tooltip>
            </Marker>
          ))}
        </MapContainer>

        <div className="map-panel">
          {personId !== "" && (
            <div style={{ marginBottom: 14 }}>
              <h4>Trail</h4>
              {last ? (
                <div className="small">
                  Last seen <b>{timeAgo(last.detected_at)}</b> at <b>{last.camera_name ?? last.camera_code}</b>
                  <div className="muted">{new Date(last.detected_at).toLocaleString()} · {trail.length} sightings</div>
                </div>
              ) : <div className="muted small">Never seen by a camera.</div>}
            </div>
          )}
          <h4>{editing ? "Pick a camera, then click on the map" : "Cameras"}</h4>
          {cams.map((c) => (
            <div key={c.id} className={`cam-row ${selected === c.id ? "selected" : ""}`} onClick={() => focus(c)}>
              <span className={`dot ${c.online ? "on" : ""}`} />
              <b>{c.camera_code}</b>
              <span className="muted">{c.lat == null ? "not placed" : c.name}</span>
            </div>
          ))}
          {editing && msg && <p className="muted small" style={{ marginBottom: 0 }}>{msg}</p>}
        </div>
        <div className="map-legend">
          <span><span className="dot on" />camera streaming</span>
          <span><span className="dot" />camera offline</span>
          <span><span className="dot off" />new alert / to verify</span>
        </div>
      </div>
    </>
  );
}
