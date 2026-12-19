import { ChangeEvent, useState } from "react";
import { api, SearchFace } from "../api";

export default function Search() {
  const [preview, setPreview] = useState("");
  const [faces, setFaces] = useState<SearchFace[] | null>(null);
  const [error, setError] = useState("");

  const pick = async (e: ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    setPreview(URL.createObjectURL(f));
    setFaces(null);
    setError("");
    try {
      setFaces(await api.searchPhoto(f));
    } catch (err) {
      setError((err as Error).message);
    }
  };

  return (
    <>
      <div className="page-head"><h2>Search by photo</h2></div>
      <div className="card">
        <label className="button">Choose a photo<input hidden type="file" accept="image/*" onChange={pick} /></label>
        {error && <p className="error">{error}</p>}
        <div className="search-res">
          {preview && <img className="preview" src={preview} alt="" />}
          <div>
            {faces?.length === 0 && <p>No face found.</p>}
            {faces?.map((f, i) => (
              <div key={i} className="card">
                <b>Face {i + 1}</b> <span className="muted">quality {f.quality.toFixed(2)}</span>
                <ol>
                  {f.hits.map((h) => (
                    <li key={h.person_id} className={h.is_match ? "match" : ""}>
                      {h.person_code} {h.full_name} - {(h.similarity * 100).toFixed(1)}% {h.is_match ? "MATCH" : ""}
                    </li>
                  ))}
                </ol>
              </div>
            ))}
          </div>
        </div>
      </div>
    </>
  );
}