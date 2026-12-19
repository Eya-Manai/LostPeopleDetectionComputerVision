import { DragEvent, FormEvent, useEffect, useState } from "react";
import { api, Camera, VideoJob } from "../api";
import { useAuth } from "../auth";
import Icon from "../components/Icon";

function nowLocal() {
  const d = new Date();
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  return d.toISOString().slice(0, 16);
}
const jobState = (s: string) => (s.startsWith("failed") ? "failed" : s);

export default function Videos() {
  const { can } = useAuth();
  const [cams, setCams] = useState<Camera[]>([]);
  const [jobs, setJobs] = useState<VideoJob[] | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [cam, setCam] = useState("");
  const [start, setStart] = useState(nowLocal());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [over, setOver] = useState(false);

  const load = () => api.videoJobs().then(setJobs);
  useEffect(() => {
    api.cameras().then((c) => { setCams(c); if (c[0]) setCam(c[0].camera_code); });
    load();
    const t = window.setInterval(load, 3000);
    return () => window.clearInterval(t);
  }, []);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setError("");
    try {
      await api.uploadVideo(file, cam, new Date(start).toISOString());
      setFile(null);
      load();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const onDrop = (e: DragEvent) => { e.preventDefault(); setOver(false); const f = e.dataTransfer.files[0]; if (f?.type.startsWith("video/")) setFile(f); };

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Recorded videos</h1>
          <p>Analyse CCTV footage after the fact. Sightings are dated: recording start + position in the video.</p>
        </div>
      </div>

      {can("admin", "operator") && (
        <form className="card" onSubmit={submit} style={{ marginBottom: 22 }}>
          <label className={`dropzone ${over ? "over" : ""}`} onDragOver={(e) => { e.preventDefault(); setOver(true); }}
                 onDragLeave={() => setOver(false)} onDrop={onDrop}>
            <Icon name={file ? "film" : "upload"} size={26} />
            {file ? <><b>{file.name}</b><span>{(file.size / 1e6).toFixed(1)} MB · click to change</span></>
                  : <><b>Drop a video here</b><span>or click to choose (mp4, avi, mov…)</span></>}
            <input hidden type="file" accept="video/*" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          </label>
          <div className="form-grid" style={{ marginTop: 14 }}>
            <label className="field">Filmed by camera
              <select value={cam} onChange={(e) => setCam(e.target.value)}>
                {cams.map((c) => <option key={c.id} value={c.camera_code}>{c.camera_code} · {c.name}</option>)}
              </select>
            </label>
            <label className="field">Recording started at<input type="datetime-local" value={start} onChange={(e) => setStart(e.target.value)} /></label>
          </div>
          {error && <p className="error" style={{ marginTop: 10 }}>{error}</p>}
          <div className="form-actions"><button className="success" disabled={!file || busy}><Icon name="scan" size={16} />{busy ? "Uploading…" : "Analyse video"}</button></div>
        </form>
      )}

      <div className="section-title"><h3>Analysis jobs</h3><span className="count">{jobs?.length ?? ""}</span></div>
      {jobs === null && <div className="skeleton" style={{ height: 80 }} />}
      {jobs?.length === 0 && <div className="empty"><Icon name="film" size={30} /><b>No video analysed yet</b></div>}
      {jobs?.map((j) => {
        const st = jobState(j.status);
        return (
          <div key={j.id} className="job">
            <div className="job-icon"><Icon name="film" /></div>
            <div style={{ minWidth: 0 }}>
              <b>{j.filename}</b>
              <div className="muted">{j.camera_code} · from {new Date(j.start_time).toLocaleString()} · {j.frames} frames · {j.faces} faces</div>
            </div>
            <div>
              <div className={`meter ${st === "done" ? "green" : st === "failed" ? "red" : "amber"}`}><i style={{ width: `${(st === "done" ? 1 : j.progress) * 100}%` }} /></div>
              <div className="muted" style={{ marginTop: 4 }}>{Math.round((st === "done" ? 1 : j.progress) * 100)}%</div>
            </div>
            <span className={`chip ${st}`} title={j.status}>{st}</span>
          </div>
        );
      })}
    </>
  );
}
