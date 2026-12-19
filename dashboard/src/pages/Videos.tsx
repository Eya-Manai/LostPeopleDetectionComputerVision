import { FormEvent, useEffect, useState } from "react";
import { api, Camera, VideoJob } from "../api";
import { useAuth } from "../auth";

function nowLocal() {
  const d = new Date();
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  return d.toISOString().slice(0, 16);
}

export default function Videos() {
  const { can } = useAuth();
  const [cams, setCams] = useState<Camera[]>([]);
  const [jobs, setJobs] = useState<VideoJob[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [cam, setCam] = useState("");
  const [start, setStart] = useState(nowLocal());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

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

  return (
    <>
      <div className="page-head"><h2>Recorded videos</h2></div>
      {can("admin", "operator") && (
        <form className="card inline-form" onSubmit={submit}>
          <input type="file" accept="video/*" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          <label>Filmed by
            <select value={cam} onChange={(e) => setCam(e.target.value)}>
              {cams.map((c) => <option key={c.id} value={c.camera_code}>{c.camera_code} - {c.name}</option>)}
            </select>
          </label>
          <label>Recording started at<input type="datetime-local" value={start} onChange={(e) => setStart(e.target.value)} /></label>
          <button disabled={!file || busy}>{busy ? "Uploading..." : "Analyse video"}</button>
          {error && <p className="error">{error}</p>}
        </form>
      )}
      <p className="muted">Each detection time = recording start + position in the video. The place = the chosen camera.</p>
      <table>
        <thead><tr><th>File</th><th>Camera</th><th>Start</th><th>Status</th><th>Progress</th><th>Frames</th><th>Faces</th></tr></thead>
        <tbody>
          {jobs.map((j) => (
            <tr key={j.id}>
              <td>{j.filename}</td><td>{j.camera_code}</td><td>{new Date(j.start_time).toLocaleString()}</td>
              <td>{j.status}</td>
              <td><progress value={j.progress} max={1} /></td><td>{j.frames}</td><td>{j.faces}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}