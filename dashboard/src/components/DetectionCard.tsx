import { useState } from "react";
import { api, Detection, fileUrl } from "../api";
import { useAuth } from "../auth";

const fmt = (iso: string) => new Date(iso).toLocaleString();

/** Side-by-side evidence: enrolled photo vs face seen by the camera + context frame. */
export default function DetectionCard({ d, onChange }: { d: Detection; onChange: (d: Detection) => void }) {
  const { can } = useAuth();
  const [note, setNote] = useState("");
  const [markFound, setMarkFound] = useState(d.category === "missing");
  const [busy, setBusy] = useState(false);

  const review = async (status: "confirmed" | "rejected") => {
    setBusy(true);
    try {
      onChange(await api.review(d.id, status, note, status === "confirmed" && markFound));
    } catch (e) {
      alert((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className={`card det ${d.status}`}>
      <div className="det-head">
        <div>
          <span className={`badge ${d.category}`}>{d.category}</span>{" "}
          <b>{d.person_code}</b> {d.full_name && <>- {d.full_name}</>}
        </div>
        <span className={`status ${d.status}`}>{d.status.replace("_", " ")}</span>
      </div>

      <div className="det-imgs">
        <figure><img src={fileUrl(d.reference_photo_path)} alt="reference" /><figcaption>Enrolled photo</figcaption></figure>
        <figure><img src={fileUrl(d.face_crop_path)} alt="seen" /><figcaption>Seen by camera</figcaption></figure>
        <figure className="wide"><img src={fileUrl(d.snapshot_path)} alt="context" /><figcaption>Context</figcaption></figure>
      </div>

      <dl className="det-meta">
        <dt>When</dt><dd>{fmt(d.detected_at)}</dd>
        <dt>Where</dt><dd>{d.camera_code} - {d.camera_name} {d.address && `(${d.address})`}</dd>
        <dt>Score</dt><dd>{(d.score * 100).toFixed(1)}% similarity over {d.hits} frames</dd>
        {d.review_note && <><dt>Note</dt><dd>{d.review_note}</dd></>}
      </dl>

      {d.status === "to_verify" && can("admin", "operator") && (
        <div className="det-actions">
          <input placeholder="Review note (optional)" value={note} onChange={(e) => setNote(e.target.value)} />
          <label><input type="checkbox" checked={markFound} onChange={(e) => setMarkFound(e.target.checked)} /> mark person as found</label>
          <button className="ok" disabled={busy} onClick={() => review("confirmed")}>Confirm</button>
          <button className="danger" disabled={busy} onClick={() => review("rejected")}>Reject (false alarm)</button>
        </div>
      )}
    </div>
  );
}