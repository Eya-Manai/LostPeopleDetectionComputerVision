import { ChangeEvent, DragEvent, useState } from "react";
import { Link } from "react-router-dom";
import { api, SearchFace } from "../api";
import Icon from "../components/Icon";

export default function Search() {
  const [preview, setPreview] = useState("");
  const [size, setSize] = useState({ w: 1, h: 1 });
  const [faces, setFaces] = useState<SearchFace[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [over, setOver] = useState(false);

  const run = async (f: File | undefined) => {
    if (!f) return;
    setPreview(URL.createObjectURL(f));
    setFaces(null);
    setError("");
    setBusy(true);
    try {
      setFaces(await api.searchPhoto(f));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const onPick = (e: ChangeEvent<HTMLInputElement>) => { run(e.target.files?.[0]); e.target.value = ""; };
  const onDrop = (e: DragEvent) => { e.preventDefault(); setOver(false); run(e.dataTransfer.files[0]); };

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Search by photo</h1>
          <p>Drop any photo: every face in it is compared with the whole watch-list.</p>
        </div>
      </div>

      <div className="search-layout">
        <div className="card">
          {!preview ? (
            <label className={`dropzone ${over ? "over" : ""}`} style={{ minHeight: 320, justifyContent: "center" }}
                   onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={onDrop}>
              <Icon name="upload" size={30} /><b>Drop a photo here</b><span>or click to choose a file</span>
              <input hidden type="file" accept="image/*" onChange={onPick} />
            </label>
          ) : (
            <>
              <div className="preview-wrap">
                <img src={preview} alt="" onLoad={(e) => setSize({ w: e.currentTarget.naturalWidth, h: e.currentTarget.naturalHeight })} />
                {faces?.map((f, i) => {
                  const [x1, y1, x2, y2] = f.bbox;
                  const best = f.hits[0];
                  return (
                    <div key={i} className={`face-box ${best?.is_match ? "match" : ""}`}
                         style={{ left: `${(x1 / size.w) * 100}%`, top: `${(y1 / size.h) * 100}%`,
                                  width: `${((x2 - x1) / size.w) * 100}%`, height: `${((y2 - y1) / size.h) * 100}%` }}>
                      <span>{i + 1}{best?.is_match ? ` · ${best.full_name ?? best.person_code}` : ""}</span>
                    </div>
                  );
                })}
              </div>
              <div className="row-actions" style={{ justifyContent: "flex-start", marginTop: 12 }}>
                <label className="btn secondary"><Icon name="upload" size={16} />Another photo<input hidden type="file" accept="image/*" onChange={onPick} /></label>
              </div>
            </>
          )}
        </div>

        <div className="card">
          <div className="card-head"><h3>Results</h3></div>
          {!preview && <p className="muted">No photo yet.</p>}
          {busy && <div className="skeleton" style={{ height: 140 }} />}
          {error && <p className="error">{error}</p>}
          {faces?.length === 0 && <div className="notice"><Icon name="scan" size={16} />No face found in this photo. Try a sharper, more frontal one.</div>}
          {faces?.map((f, i) => (
            <div key={i} style={{ marginBottom: 18 }}>
              <div className="card-head" style={{ marginBottom: 6 }}>
                <b>Face {i + 1}</b><span className="muted small">quality {f.quality.toFixed(2)}</span><span className="spacer" />
                {f.hits[0]?.is_match ? <span className="chip wanted">match</span> : <span className="chip">no match</span>}
              </div>
              {f.hits.map((h) => (
                <div key={h.person_id} className="hit">
                  <span><Link to={`/persons/${h.person_id}`}>{h.full_name ?? h.person_code}</Link> <span className="muted small">{h.person_code}</span></span>
                  <b className={h.is_match ? "ok-text" : "muted"}>{(h.similarity * 100).toFixed(1)}%</b>
                  <div className={`meter ${h.is_match ? "green" : ""}`}><i style={{ width: `${Math.max(0, h.similarity) * 100}%` }} /></div>
                </div>
              ))}
            </div>
          ))}
        </div>
      </div>
    </>
  );
}
