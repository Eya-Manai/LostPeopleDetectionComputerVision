import { FormEvent, useEffect, useState } from "react";
import { api, Camera } from "../api";
import { useAuth } from "../auth";

const empty = { camera_code: "", name: "", address: "", lat: "", lon: "", source_url: "" };

export default function Cameras() {
  const { can } = useAuth();
  const [items, setItems] = useState<Camera[]>([]);
  const [f, setF] = useState(empty);
  const [error, setError] = useState("");

  const load = async () => setItems(await api.cameras());
  useEffect(() => {
    load();
    const t = window.setInterval(load, 10000);   // refresh online status
    return () => window.clearInterval(t);
  }, []);

  const create = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await api.createCamera({
        camera_code: f.camera_code.toUpperCase(), name: f.name || null, address: f.address || null,
        lat: f.lat ? Number(f.lat) : null, lon: f.lon ? Number(f.lon) : null, source_url: f.source_url || null,
      });
      setF(empty);
      load();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  return (
    <>
      <div className="page-head"><h2>Cameras</h2></div>
      {can("admin") && (
        <form className="card inline-form" onSubmit={create}>
          <input required placeholder="Code e.g. CAM04" value={f.camera_code} onChange={(e) => setF({ ...f, camera_code: e.target.value })} />
          <input placeholder="Name" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
          <input placeholder="Address" value={f.address} onChange={(e) => setF({ ...f, address: e.target.value })} />
          <input placeholder="Latitude" value={f.lat} onChange={(e) => setF({ ...f, lat: e.target.value })} />
          <input placeholder="Longitude" value={f.lon} onChange={(e) => setF({ ...f, lon: e.target.value })} />
          <input placeholder="Source (rtsp://, http://, 0)" value={f.source_url} onChange={(e) => setF({ ...f, source_url: e.target.value })} />
          <button type="submit">Add camera</button>
          {error && <p className="error">{error}</p>}
        </form>
      )}
      <table>
        <thead><tr><th>Code</th><th>Name</th><th>Address</th><th>GPS</th><th>Source</th><th>Worker</th></tr></thead>
        <tbody>
          {items.map((c) => (
            <tr key={c.id}>
              <td><b>{c.camera_code}</b></td><td>{c.name}</td><td>{c.address}</td>
              <td>{c.lat != null ? `${c.lat.toFixed(4)}, ${c.lon?.toFixed(4)}` : "-"}</td>
              <td><code>{c.source_url}</code></td>
              <td><span className={`live ${c.online ? "on" : ""}`}>{c.online ? "online" : "offline"}</span></td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="muted">A camera is "online" when its camera-worker sent a heartbeat in the last 30 s.</p>
    </>
  );
}