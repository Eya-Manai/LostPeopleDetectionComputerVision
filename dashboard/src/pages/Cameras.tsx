import { FormEvent, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, Camera } from "../api";
import { useAuth } from "../auth";
import Icon, { IconName } from "../components/Icon";
import Modal from "../components/Modal";

const empty = { camera_code: "", name: "", address: "", lat: "", lon: "", source_url: "" };

function sourceKind(src: string | null): { icon: IconName; label: string } {
  if (!src) return { icon: "x", label: "no source" };
  if (/^\d+$/.test(src)) return { icon: "webcam", label: `webcam ${src}` };
  if (src.includes("://")) return { icon: "wifi", label: "network stream" };
  return { icon: "film", label: "video file (loops)" };
}

export default function Cameras() {
  const { can } = useAuth();
  const [items, setItems] = useState<Camera[] | null>(null);
  const [adding, setAdding] = useState(false);

  const load = async () => setItems(await api.cameras());
  useEffect(() => {
    load();
    const t = window.setInterval(load, 10000);   // refresh online status
    return () => window.clearInterval(t);
  }, []);

  const toggle = async (c: Camera, active: boolean) => {
    setItems((xs) => xs?.map((x) => (x.id === c.id ? { ...x, active } : x)) ?? null);
    await api.updateCamera({ ...c, active });
    load();
  };
  const online = items?.filter((c) => c.online).length ?? 0;

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Cameras</h1>
          <p>{items ? `${items.length} cameras · ${online} streaming` : "Loading…"}</p>
        </div>
        <div className="actions">
          {can("admin") && <button onClick={() => setAdding(true)}><Icon name="plus" size={16} />Add camera</button>}
        </div>
      </div>

      {items === null ? <div className="skeleton" style={{ height: 260 }} /> : items.length === 0 ? (
        <div className="empty"><Icon name="camera" size={34} /><b>No camera yet</b>Add your webcam (source <code>0</code>), a phone or an IP camera.</div>
      ) : (
        <table>
          <thead><tr><th>Camera</th><th>Location</th><th>Source</th><th>Status</th><th>Active</th><th /></tr></thead>
          <tbody>
            {items.map((c) => {
              const k = sourceKind(c.source_url);
              return (
                <tr key={c.id} style={{ opacity: c.active ? 1 : 0.55 }}>
                  <td><b>{c.camera_code}</b><div className="muted small">{c.name}</div></td>
                  <td>{c.address ?? <span className="dim">–</span>}
                    <div className="muted small">{c.lat != null ? `${c.lat.toFixed(4)}, ${c.lon?.toFixed(4)}` : "not on the map"}</div></td>
                  <td><span className="source" title={c.source_url ?? ""}><Icon name={k.icon} size={14} />{k.label}</span>
                    <div className="dim small" style={{ maxWidth: 260, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{c.source_url}</div></td>
                  <td><span className={`chip ${c.online ? "online" : "offline"}`}><span className={`dot ${c.online ? "on" : ""}`} />{c.online ? "streaming" : "offline"}</span></td>
                  <td>
                    <label className="switch" title={can("admin") ? "Inactive cameras are not run" : "admin only"}>
                      <input type="checkbox" checked={c.active} disabled={!can("admin")} onChange={(e) => toggle(c, e.target.checked)} /><i />
                    </label>
                  </td>
                  <td>
                    <div className="row-actions">
                      <Link className="btn secondary sm" to={`/live/${c.camera_code}`}><Icon name="video" size={14} />Live</Link>
                      <Link className="btn secondary sm" to="/map"><Icon name="pin" size={14} />{c.lat == null ? "Place" : "Map"}</Link>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}

      <div className="notice" style={{ marginTop: 16 }}>
        <Icon name="activity" size={16} />
        <div><code>npm run cameras</code> runs every <b>active</b> camera that has a source; a video file plays in a loop, in real time,
          like a live camera. Turn a YouTube video into a camera with{" "}
          <code>npm run youtube-camera -- URL CAM07 --name "…" --lat … --lon …</code>.</div>
      </div>

      {adding && <AddCamera onClose={() => setAdding(false)} onCreated={() => { setAdding(false); load(); }} />}
    </>
  );
}

function AddCamera({ onClose, onCreated }: { onClose: () => void; onCreated: () => void }) {
  const [f, setF] = useState(empty);
  const [error, setError] = useState("");
  const set = (k: keyof typeof empty) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await api.createCamera({
        camera_code: f.camera_code.toUpperCase(), name: f.name || null, address: f.address || null,
        lat: f.lat ? Number(f.lat) : null, lon: f.lon ? Number(f.lon) : null, source_url: f.source_url || null,
      });
      onCreated();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  return (
    <Modal title="Add a camera" onClose={onClose}>
      <form onSubmit={submit}>
        <div className="form-grid">
          <label className="field">Code *<input required autoFocus placeholder="CAM07" value={f.camera_code} onChange={set("camera_code")} /></label>
          <label className="field">Name<input placeholder="Main entrance" value={f.name} onChange={set("name")} /></label>
          <label className="field full">Source
            <input placeholder="0 = webcam · rtsp://… · http://phone-ip:8080/video · videos/cameras/x.mp4" value={f.source_url} onChange={set("source_url")} />
          </label>
          <label className="field full">Address<input value={f.address} onChange={set("address")} /></label>
          <label className="field">Latitude<input placeholder="36.8065" value={f.lat} onChange={set("lat")} /></label>
          <label className="field">Longitude<input placeholder="10.1815" value={f.lon} onChange={set("lon")} /></label>
        </div>
        <p className="muted small">No coordinates? Leave them empty and drag the camera on the Map page.</p>
        {error && <p className="error">{error}</p>}
        <div className="form-actions">
          <button type="button" className="secondary" onClick={onClose}>Cancel</button>
          <button className="success"><Icon name="check" size={16} />Add camera</button>
        </div>
      </form>
    </Modal>
  );
}
