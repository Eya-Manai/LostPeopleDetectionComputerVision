import { FormEvent, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, fileUrl, Person } from "../api";
import { useAuth } from "../auth";
import Icon from "../components/Icon";
import Modal from "../components/Modal";

type PersonForm = { person_code: string; category: "missing" | "wanted"; full_name: string; birth_year: string; reason: string; last_seen_place: string };
const empty: PersonForm = { person_code: "", category: "missing", full_name: "", birth_year: "", reason: "", last_seen_place: "" };
const FILTERS = [{ k: "", label: "All" }, { k: "missing", label: "Missing" }, { k: "wanted", label: "Wanted" }, { k: "found", label: "Found / closed" }];

export const initials = (p: Person) => (p.full_name ?? p.person_code).split(/\s+/).map((w) => w[0]).slice(0, 2).join("");

export default function Persons() {
  const { can } = useAuth();
  const navigate = useNavigate();
  const [items, setItems] = useState<Person[] | null>(null);
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState("");
  const [adding, setAdding] = useState(false);

  useEffect(() => {
    const t = window.setTimeout(() => api.persons(q ? `?q=${encodeURIComponent(q)}` : "").then(setItems), 200);
    return () => window.clearTimeout(t);
  }, [q]);

  const shown = (items ?? []).filter((p) =>
    !filter ? true : filter === "found" ? p.status !== "active" : p.category === filter && p.status === "active");

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Watch-list</h1>
          <p>People the cameras look for. Only <b>active</b> people raise alerts.</p>
        </div>
        <div className="actions">
          <div className="search-box">
            <Icon name="search" size={16} />
            <input placeholder="Search name or code" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          {can("admin", "operator") && <button onClick={() => setAdding(true)}><Icon name="plus" size={16} />Add person</button>}
        </div>
      </div>

      <div className="seg" style={{ marginBottom: 16 }}>
        {FILTERS.map((f) => <button key={f.k} className={filter === f.k ? "active" : ""} onClick={() => setFilter(f.k)}>{f.label}</button>)}
      </div>

      {items === null && <div className="person-grid">{[0, 1, 2, 3].map((i) => <div key={i} className="skeleton" style={{ height: 280 }} />)}</div>}
      {items !== null && shown.length === 0 && (
        <div className="empty"><Icon name="users" size={34} /><b>No one here</b>
          {q ? "No person matches this search." : "Add a person, then upload 3 to 10 photos of their face."}</div>
      )}
      <div className="person-grid">
        {shown.map((p) => (
          <Link key={p.id} to={`/persons/${p.id}`} className="person-card">
            <div className="person-photo">
              {p.photos[0] ? <img src={fileUrl(p.photos[0].file_path)} alt="" /> : <div className="initials">{initials(p)}</div>}
              <div className="chips">
                <span className={`chip ${p.category}`}>{p.category}</span>
                {p.status !== "active" && <span className={`chip ${p.status}`}>{p.status}</span>}
              </div>
            </div>
            <div className="body">
              <b>{p.full_name ?? "Unnamed"}</b>
              <span className="muted small">{p.person_code}{p.last_seen_place ? ` · last seen ${p.last_seen_place}` : ""}</span>
              <div className="meta">
                <span className={p.photos.length < 3 ? "warn" : ""} title="Reference photos (3+ recommended)">
                  <Icon name="scan" size={13} />{p.photos.length} photo{p.photos.length === 1 ? "" : "s"}
                </span>
                <span className={p.consent_path ? "" : "warn"}><Icon name="file" size={13} />{p.consent_path ? "consent" : "no consent"}</span>
              </div>
            </div>
          </Link>
        ))}
      </div>

      {adding && <AddPerson onClose={() => setAdding(false)} onCreated={(p) => navigate(`/persons/${p.id}`)} />}
    </>
  );
}

function AddPerson({ onClose, onCreated }: { onClose: () => void; onCreated: (p: Person) => void }) {
  const [f, setF] = useState<PersonForm>(empty);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k: keyof PersonForm) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      onCreated(await api.createPerson({
        person_code: f.person_code.toUpperCase(), category: f.category, full_name: f.full_name || null,
        reason: f.reason || null, last_seen_place: f.last_seen_place || null,
        birth_year: f.birth_year ? Number(f.birth_year) : null,
      }));
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  return (
    <Modal title="Add a person to the watch-list" onClose={onClose}>
      <form onSubmit={submit}>
        <div className="form-grid">
          <label className="field">Code *<input required autoFocus placeholder="LOST-0002" value={f.person_code} onChange={set("person_code")} /></label>
          <label className="field">Category
            <select value={f.category} onChange={set("category")}><option value="missing">Missing person</option><option value="wanted">Wanted person</option></select>
          </label>
          <label className="field full">Full name<input value={f.full_name} onChange={set("full_name")} /></label>
          <label className="field">Birth year<input type="number" value={f.birth_year} onChange={set("birth_year")} /></label>
          <label className="field">Last seen place<input value={f.last_seen_place} onChange={set("last_seen_place")} /></label>
          <label className="field full">Reason / notes<input value={f.reason} onChange={set("reason")} /></label>
        </div>
        {error && <p className="error" style={{ marginTop: 12 }}>{error}</p>}
        <div className="notice" style={{ marginTop: 14 }}><Icon name="scan" size={16} />Next step: upload 3–10 clear face photos and the consent form.</div>
        <div className="form-actions">
          <button type="button" className="secondary" onClick={onClose}>Cancel</button>
          <button className="success" disabled={busy}><Icon name="check" size={16} />{busy ? "Creating…" : "Create and add photos"}</button>
        </div>
      </form>
    </Modal>
  );
}
