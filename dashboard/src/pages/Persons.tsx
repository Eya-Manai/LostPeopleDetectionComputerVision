import { FormEvent, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, fileUrl, Person } from "../api";
import { useAuth } from "../auth";

type PersonForm = { person_code: string; category: "missing" | "wanted"; full_name: string; birth_year: string; reason: string; last_seen_place: string };
const empty: PersonForm = { person_code: "", category: "missing", full_name: "", birth_year: "", reason: "", last_seen_place: "" };

export default function Persons() {
  const { can } = useAuth();
  const [items, setItems] = useState<Person[]>([]);
  const [q, setQ] = useState("");
  const [form, setForm] = useState<PersonForm>(empty);
  const [error, setError] = useState("");

  const load = async () => setItems(await api.persons(q ? `?q=${encodeURIComponent(q)}` : ""));
  useEffect(() => { load(); }, [q]); // eslint-disable-line react-hooks/exhaustive-deps

  const create = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await api.createPerson({
        person_code: form.person_code.toUpperCase(), category: form.category,
        full_name: form.full_name || null, reason: form.reason || null,
        last_seen_place: form.last_seen_place || null,
        birth_year: form.birth_year ? Number(form.birth_year) : null,
      });
      setForm(empty);
      load();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  return (
    <>
      <div className="page-head"><h2>Watch-list</h2>
        <input className="search" placeholder="Search name or code" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>

      {can("admin", "operator") && (
        <form className="card inline-form" onSubmit={create}>
          <input required placeholder="Code e.g. LOST-0002" value={form.person_code}
                 onChange={(e) => setForm({ ...form, person_code: e.target.value })} />
          <select value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value as "missing" | "wanted" })}>
            <option value="missing">missing</option><option value="wanted">wanted</option>
          </select>
          <input placeholder="Full name" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
          <input placeholder="Birth year" type="number" value={form.birth_year} onChange={(e) => setForm({ ...form, birth_year: e.target.value })} />
          <input placeholder="Reason" value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })} />
          <input placeholder="Last seen place" value={form.last_seen_place} onChange={(e) => setForm({ ...form, last_seen_place: e.target.value })} />
          <button type="submit">Add person</button>
          {error && <p className="error">{error}</p>}
        </form>
      )}

      <table>
        <thead><tr><th></th><th>Code</th><th>Name</th><th>Category</th><th>Status</th><th>Photos</th><th>Consent</th></tr></thead>
        <tbody>
          {items.map((p) => (
            <tr key={p.id}>
              <td>{p.photos[0] ? <img className="thumb" src={fileUrl(p.photos[0].file_path)} alt="" /> : <div className="thumb empty" />}</td>
              <td><Link to={`/persons/${p.id}`}>{p.person_code}</Link></td>
              <td>{p.full_name}</td>
              <td><span className={`badge ${p.category}`}>{p.category}</span></td>
              <td><span className={`status ${p.status}`}>{p.status}</span></td>
              <td className={p.photos.length < 3 ? "warn" : ""}>{p.photos.length}{p.photos.length < 3 && " (add more)"}</td>
              <td>{p.consent_path ? "yes" : <span className="warn">missing</span>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}