import { ChangeEvent, DragEvent, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, Detection, fileUrl, Person } from "../api";
import { useAuth } from "../auth";
import { timeAgo } from "../components/DetectionCard";
import Icon from "../components/Icon";
import { Lightbox } from "../components/Modal";
import { initials } from "./Persons";

export default function PersonDetail() {
  const id = Number(useParams().id);
  const nav = useNavigate();
  const { can } = useAuth();
  const [p, setP] = useState<Person | null>(null);
  const [dets, setDets] = useState<Detection[]>([]);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const [over, setOver] = useState(false);
  const [zoom, setZoom] = useState<string | null>(null);

  const load = async () => {
    const [person, d] = await Promise.all([api.person(id), api.detections(`?person_id=${id}`)]);
    setP(person);
    setDets(d);
  };
  useEffect(() => { load(); }, [id]); // eslint-disable-line react-hooks/exhaustive-deps

  const upload = async (files: File[]) => {
    if (!files.length) return;
    setBusy(true);
    const results: string[] = [];
    for (const f of files) {
      try {
        const ph = await api.addPhoto(id, f);
        results.push(`✓ ${f.name} (quality ${ph.quality?.toFixed(2)})`);
      } catch (err) {
        results.push(`✗ ${f.name}: ${(err as Error).message}`);
      }
    }
    setMsg(results.join("\n"));
    setBusy(false);
    load();
  };
  const onPick = (e: ChangeEvent<HTMLInputElement>) => { const fs = Array.from(e.target.files ?? []); e.target.value = ""; upload(fs); };
  const onDrop = (e: DragEvent) => { e.preventDefault(); setOver(false); upload(Array.from(e.dataTransfer.files).filter((f) => f.type.startsWith("image/"))); };
  const consent = async (e: ChangeEvent<HTMLInputElement>) => { const f = e.target.files?.[0]; if (f) { await api.uploadConsent(id, f); load(); } };
  const setStatus = async (status: Person["status"]) => { await api.updatePerson(id, { status }); load(); };
  const remove = async () => {
    if (!confirm(`Delete ${p?.person_code} and ALL photos, snapshots and detections? This cannot be undone.`)) return;
    await api.deletePerson(id);
    nav("/persons");
  };

  if (!p) return <div className="skeleton" style={{ height: 300 }} />;
  const seen = dets.filter((d) => d.status !== "rejected");
  const last = seen[0];
  const editor = can("admin", "operator");

  return (
    <>
      <Link to="/persons" className="muted small"><Icon name="left" size={13} className="inline" /> Watch-list</Link>
      <div className="hero card" style={{ marginTop: 10 }}>
        {p.photos[0] ? <img className="hero-photo" src={fileUrl(p.photos[0].file_path)} alt="" /> : <div className="hero-photo">{initials(p)}</div>}
        <div>
          <h1>{p.full_name ?? "Unnamed person"} <span className={`chip ${p.category}`}>{p.category}</span> <span className={`chip ${p.status}`}>{p.status}</span></h1>
          <p className="muted" style={{ margin: "6px 0 0" }}>{p.person_code}</p>
          {p.status !== "active" && (
            <div className="notice warn" style={{ marginTop: 12 }}><Icon name="eye" size={16} />
              This person is <b>&nbsp;{p.status}</b>: cameras do not look for them. Re-activate to search again.</div>
          )}
          <div className="info-grid">
            <div><span>Last seen by a camera</span>{last ? <>{timeAgo(last.detected_at)} · <Link to={`/live/${last.camera_code}`}>{last.camera_name ?? last.camera_code}</Link></> : "never"}</div>
            <div><span>Last known place (report)</span>{p.last_seen_place ?? "–"}</div>
            <div><span>Birth year</span>{p.birth_year ?? "–"}</div>
            <div><span>Reason</span>{p.reason ?? "–"}</div>
            <div><span>Consent form</span>{p.consent_path ? <a href={fileUrl(p.consent_path)} target="_blank" rel="noreferrer">view document</a> : <span className="warn">missing</span>}</div>
          </div>
          <div className="row-actions" style={{ justifyContent: "flex-start", flexWrap: "wrap" }}>
            {seen.length > 0 && <Link className="btn" to={`/map?person=${p.id}`}><Icon name="route" size={16} />Show trail on map</Link>}
            {editor && <label className="btn secondary"><Icon name="file" size={16} />Upload consent<input hidden type="file" accept=".pdf,image/*" onChange={consent} /></label>}
            {editor && p.status !== "active" && <button className="success" onClick={() => setStatus("active")}><Icon name="eye" size={16} />Re-activate search</button>}
            {editor && p.status === "active" && <button className="warning" onClick={() => setStatus("closed")}><Icon name="pause" size={16} />Close case</button>}
            {can("admin") && <button className="danger" onClick={remove}><Icon name="trash" size={16} />Delete (erasure)</button>}
          </div>
        </div>
      </div>

      <div className="section-title"><h3>Reference photos</h3><span className="count">{p.photos.length}</span>
        {p.photos.length < 3 && <span className="chip to_verify">add at least 3</span>}</div>
      <div className="gallery">
        {p.photos.map((ph) => (
          <figure key={ph.id}>
            <img src={fileUrl(ph.file_path)} alt="" onClick={() => setZoom(fileUrl(ph.file_path))} />
            <figcaption>
              <span title="Face quality: sharpness, frontal pose, size">quality {ph.quality?.toFixed(2)}</span>
              {editor && <button className="icon-btn danger" style={{ width: 24, height: 24 }} title="Remove photo"
                                 onClick={async () => { await api.deletePhoto(id, ph.id); load(); }}><Icon name="trash" size={13} /></button>}
            </figcaption>
          </figure>
        ))}
        {editor && (
          <label className={`dropzone ${over ? "over" : ""}`} onDragOver={(e) => { e.preventDefault(); setOver(true); }}
                 onDragLeave={() => setOver(false)} onDrop={onDrop}>
            <Icon name="upload" size={22} />
            <b>{busy ? "Uploading…" : "Add photos"}</b>
            <span className="small">drop or click</span>
            <input hidden type="file" accept="image/*" multiple onChange={onPick} />
          </label>
        )}
      </div>
      {msg && <pre className="msg">{msg}</pre>}
      <p className="muted small">Best results: 3–10 photos — front, slightly left/right, with and without glasses, different lighting.</p>

      <div className="section-title"><h3>Sightings</h3><span className="count">{dets.length}</span></div>
      {dets.length === 0 ? (
        <div className="empty"><Icon name="video" size={30} /><b>Not seen yet</b>Alerts appear here as soon as a camera recognises this person.</div>
      ) : (
        <ul className="timeline">
          {dets.map((d) => (
            <li key={d.id} className={d.status}>
              {d.face_crop_path ? <img src={fileUrl(d.face_crop_path)} alt="" /> : <span className="thumb empty" />}
              <div>
                <b>{d.camera_name ?? d.camera_code}</b> <span className="muted small">{d.address}</span>
                <div className="muted small">{new Date(d.detected_at).toLocaleString()} · {timeAgo(d.detected_at)} · {(d.score * 100).toFixed(1)}%</div>
              </div>
              <span className={`chip ${d.status}`}>{d.status.replace("_", " ")}</span>
            </li>
          ))}
        </ul>
      )}
      {zoom && <Lightbox src={zoom} onClose={() => setZoom(null)} />}
    </>
  );
}
