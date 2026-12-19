import { ChangeEvent, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, Detection, fileUrl, Person } from "../api";
import { useAuth } from "../auth";

export default function PersonDetail() {
  const id = Number(useParams().id);
  const nav = useNavigate();
  const { can } = useAuth();
  const [p, setP] = useState<Person | null>(null);
  const [dets, setDets] = useState<Detection[]>([]);
  const [msg, setMsg] = useState("");

  const load = async () => {
    setP(await api.person(id));
    setDets(await api.detections(`?person_id=${id}`));
  };
  useEffect(() => { load(); }, [id]); // eslint-disable-line react-hooks/exhaustive-deps

  const upload = async (e: ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files ?? []);
    e.target.value = "";
    const results: string[] = [];
    for (const f of files) {
      try {
        const ph = await api.addPhoto(id, f);
        results.push(`OK ${f.name} (quality ${ph.quality?.toFixed(2)})`);
      } catch (err) {
        results.push(`REFUSED ${f.name}: ${(err as Error).message}`);
      }
    }
    setMsg(results.join("\n"));
    load();
  };

  const consent = async (e: ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (f) { await api.uploadConsent(id, f); load(); }
  };

  const setStatus = async (status: Person["status"]) => { await api.updatePerson(id, { status }); load(); };

  const remove = async () => {
    if (!confirm(`Delete ${p?.person_code} and ALL photos, snapshots and detections? This cannot be undone.`)) return;
    await api.deletePerson(id);
    nav("/persons");
  };

  if (!p) return <p>Loading...</p>;
  return (
    <>
      <div className="page-head">
        <h2>{p.person_code} {p.full_name && `- ${p.full_name}`}</h2>
        <span className={`status ${p.status}`}>{p.status}</span>
      </div>

      <div className="card">
        <dl className="det-meta">
          <dt>Category</dt><dd>{p.category}</dd>
          <dt>Birth year</dt><dd>{p.birth_year ?? "-"}</dd>
          <dt>Reason</dt><dd>{p.reason ?? "-"}</dd>
          <dt>Last seen</dt><dd>{p.last_seen_place ?? "-"}</dd>
          <dt>Consent</dt><dd>{p.consent_path ? <a href={fileUrl(p.consent_path)} target="_blank">view</a> : <span className="warn">missing</span>}</dd>
        </dl>
        {can("admin", "operator") && (
          <div className="row">
            <label className="button">Upload photos<input hidden type="file" accept="image/*" multiple onChange={upload} /></label>
            <label className="button secondary">Upload consent<input hidden type="file" accept=".pdf,image/*" onChange={consent} /></label>
            {p.status !== "active" && <button className="secondary" onClick={() => setStatus("active")}>Re-activate</button>}
            {p.status === "active" && <button className="secondary" onClick={() => setStatus("closed")}>Close case</button>}
            {can("admin") && <button className="danger" onClick={remove}>Delete (erasure)</button>}
          </div>
        )}
        {msg && <pre className="msg">{msg}</pre>}
        <p className="muted">Tip: 3-10 photos per person: front, slight left/right, with/without glasses, different light.</p>
      </div>

      <h3>Reference photos ({p.photos.length})</h3>
      <div className="photos">
        {p.photos.map((ph) => (
          <figure key={ph.id}>
            <img src={fileUrl(ph.file_path)} alt="" />
            <figcaption>q={ph.quality?.toFixed(2)}
              {can("admin", "operator") && <button className="link" onClick={async () => { await api.deletePhoto(id, ph.id); load(); }}>remove</button>}
            </figcaption>
          </figure>
        ))}
      </div>

      <h3>Sightings timeline ({dets.length})</h3>
      <table>
        <thead><tr><th>When</th><th>Camera</th><th>Place</th><th>Score</th><th>Status</th></tr></thead>
        <tbody>
          {dets.map((d) => (
            <tr key={d.id}>
              <td>{new Date(d.detected_at).toLocaleString()}</td><td>{d.camera_code}</td>
              <td>{d.address}</td><td>{(d.score * 100).toFixed(1)}%</td>
              <td><span className={`status ${d.status}`}>{d.status}</span></td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}