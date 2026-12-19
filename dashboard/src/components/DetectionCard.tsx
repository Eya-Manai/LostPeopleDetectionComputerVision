import { useState } from "react";
import { Link } from "react-router-dom";
import { api, Detection, fileUrl } from "../api";
import { useAuth } from "../auth";
import Icon from "./Icon";
import { Lightbox } from "./Modal";

export function timeAgo(iso: string): string {
  const s = Math.round((Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return `${Math.floor(s / 86400)} d ago`;
}

const level = (score: number) => (score >= 0.6 ? "green" : score >= 0.45 ? "amber" : "red");

/** One alert = the evidence a human needs to decide: enrolled photo vs face seen, the scene, where/when. */
export default function DetectionCard({ d, onChange, onDelete }: {
  d: Detection; onChange: (d: Detection) => void; onDelete?: (id: string) => void;
}) {
  const { can } = useAuth();
  const [sure, setSure] = useState(false);       // 2-click delete: no blocking browser dialog
  const erase = async () => {
    if (!sure) { setSure(true); window.setTimeout(() => setSure(false), 4000); return; }
    await api.deleteDetection(d.id);
    onDelete?.(d.id);
    window.dispatchEvent(new Event("findback:reviewed"));
  };
  const [note, setNote] = useState("");
  const [markFound, setMarkFound] = useState(false);
  const [busy, setBusy] = useState(false);
  const [zoom, setZoom] = useState<{ src: string; caption: string } | null>(null);

  const review = async (status: "confirmed" | "rejected") => {
    setBusy(true);
    try {
      onChange(await api.review(d.id, status, note, status === "confirmed" && markFound));
      window.dispatchEvent(new Event("findback:reviewed"));
    } catch (e) {
      alert((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const show = (src: string, caption: string) => src && setZoom({ src, caption });
  const ref = fileUrl(d.reference_photo_path), seen = fileUrl(d.face_crop_path), scene = fileUrl(d.snapshot_path);

  return (
    <article className={`det ${d.status}`}>
      <header className="det-head">
        <div className="who">
          <Link to={`/persons/${d.person_id}`}><b>{d.full_name ?? d.person_code}</b></Link>
          <div>{d.person_code} · {timeAgo(d.detected_at)}</div>
        </div>
        <span className={`chip ${d.category}`}>{d.category}</span>
        <span className={`chip ${d.status}`}>{d.status.replace("_", " ")}</span>
        {onDelete && can("admin") && (
          <button className={sure ? "danger sm" : "icon-btn danger"} onClick={erase}
                  title="Delete this alert and its photos">
            <Icon name="trash" size={15} />{sure && "Delete?"}
          </button>
        )}
      </header>

      <div className="det-body">
        <div className="evidence">
          <figure><img src={ref} alt="enrolled" onClick={() => show(ref, "Enrolled reference photo")} /><figcaption>Enrolled</figcaption></figure>
          <figure><img src={seen} alt="seen" onClick={() => show(seen, "Face seen by the camera")} /><figcaption>Camera</figcaption></figure>
          <div className="similarity">
            <span><b>{(d.score * 100).toFixed(1)}%</b> similarity · {d.hits} frames</span>
            <div className={`meter ${level(d.score)}`}><i style={{ width: `${Math.min(100, d.score * 100)}%` }} /></div>
          </div>
        </div>
        <div>
          <div className="context">
            <img src={scene} alt="scene" onClick={() => show(scene, `${d.camera_code} · ${new Date(d.detected_at).toLocaleString()}`)} />
          </div>
          <dl className="facts">
            <dt><Icon name="clock" size={13} />When</dt><dd>{new Date(d.detected_at).toLocaleString()}</dd>
            <dt><Icon name="camera" size={13} />Camera</dt>
            <dd><Link to={`/live/${d.camera_code}`}>{d.camera_code}</Link> · {d.camera_name}</dd>
            {d.address && <><dt><Icon name="pin" size={13} />Place</dt><dd>{d.address}</dd></>}
          </dl>
        </div>
      </div>

      {d.review_note && <div className="det-note"><b>Note:</b> {d.review_note}</div>}

      {d.status === "to_verify" && can("admin", "operator") && (
        <footer className="det-actions">
          <input placeholder="Review note (optional)" value={note} onChange={(e) => setNote(e.target.value)} />
          {d.category === "missing" && (
            <label title="Stops searching for this person after confirming">
              <input type="checkbox" checked={markFound} onChange={(e) => setMarkFound(e.target.checked)} /> mark as found
            </label>
          )}
          <button className="success sm" disabled={busy} onClick={() => review("confirmed")}><Icon name="check" size={15} />Confirm · verified</button>
          <button className="danger sm" disabled={busy} onClick={() => review("rejected")}><Icon name="x" size={15} />Reject · false alarm</button>
        </footer>
      )}
      {zoom && <Lightbox src={zoom.src} caption={zoom.caption} onClose={() => setZoom(null)} />}
    </article>
  );
}
