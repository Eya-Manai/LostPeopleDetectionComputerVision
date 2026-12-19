import { useCallback, useEffect, useState } from "react";
import { api, Detection } from "../api";
import { useAuth } from "../auth";
import { useAlertCenter, useOnAlert } from "../components/AlertCenter";
import DetectionCard from "../components/DetectionCard";
import Icon, { IconName } from "../components/Icon";
import Modal from "../components/Modal";

const TABS = [
  { key: "to_verify", label: "To verify" },
  { key: "confirmed", label: "Confirmed" },
  { key: "rejected", label: "False alarms" },
  { key: "", label: "All" },
];

function Kpi({ icon, value, label, tone }: { icon: IconName; value: string | number; label: string; tone?: string }) {
  return (
    <div className={`kpi ${tone ?? ""}`}>
      <div className="kpi-icon"><Icon name={icon} size={20} /></div>
      <div><b>{value}</b><span>{label}</span></div>
    </div>
  );
}

export default function Alerts() {
  const [tab, setTab] = useState("to_verify");
  const [items, setItems] = useState<Detection[] | null>(null);
  const [stats, setStats] = useState<Record<string, any> | null>(null);
  const { connected } = useAlertCenter();
  const { can } = useAuth();
  const [erasing, setErasing] = useState(false);
  const [done, setDone] = useState("");

  const load = useCallback(async () => {
    const [d, s] = await Promise.all([api.detections(tab ? `?status=${tab}` : ""), api.stats()]);
    setItems(d);
    setStats(s);
  }, [tab]);
  useEffect(() => { setItems(null); load(); }, [load]);
  useOnAlert(() => load());       // the toast itself is shown by the AlertCenter, on every page

  const replace = (d: Detection) => {
    setItems((xs) => (xs ?? []).map((x) => (x.id === d.id ? d : x)).filter((x) => !tab || x.status === tab));
    api.stats().then(setStats);
  };
  const s = stats?.detections_by_status ?? {};
  const count = (k: string) => (k ? s[k] ?? 0 : Object.values(s).reduce((a: number, b) => a + (b as number), 0));

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Alerts</h1>
          <p>Every match is checked by a human before anyone acts on it.</p>
        </div>
        <div className="actions">
          <span className="pill"><span className={`dot ${connected ? "on" : "off"}`} />{connected ? "Receiving live alerts" : "Live alerts offline"}</span>
          {can("admin") && count(tab) > 0 && (
            <button className="danger" onClick={() => setErasing(true)}>
              <Icon name="trash" size={16} />{tab ? `Delete all ${TABS.find((t) => t.key === tab)!.label.toLowerCase()}` : "Delete all alerts"}
            </button>
          )}
        </div>
      </div>

      <div className="kpis">
        <Kpi icon="bell" tone="amber" value={s.to_verify ?? 0} label="To verify" />
        <Kpi icon="check" tone="green" value={s.confirmed ?? 0} label="Confirmed" />
        <Kpi icon="x" tone="red" value={s.rejected ?? 0} label="False alarms" />
        <Kpi icon="activity" tone="blue" label="Precision (reviewed)"
             value={stats?.review_precision != null ? `${(stats.review_precision * 100).toFixed(0)}%` : "–"} />
        <Kpi icon="users" tone="cyan" value={stats?.persons_active ?? "–"} label="Active on watch-list" />
      </div>

      <div className="page-head" style={{ marginBottom: 14 }}>
        <div className="seg">
          {TABS.map((t) => (
            <button key={t.key} className={tab === t.key ? "active" : ""} onClick={() => setTab(t.key)}>
              {t.label} <span className="n">{count(t.key)}</span>
            </button>
          ))}
        </div>
      </div>

      {items === null && <div className="det-grid">{[0, 1].map((i) => <div key={i} className="skeleton" style={{ height: 330 }} />)}</div>}
      {items?.length === 0 && (
        <div className="empty">
          <Icon name={tab === "to_verify" ? "check" : "bell"} size={34} />
          <b>{tab === "to_verify" ? "All caught up" : "Nothing here"}</b>
          {tab === "to_verify" ? "New matches appear here instantly, with a sound and a notification." : "No alert with this status."}
        </div>
      )}
      {done && <div className="notice" style={{ marginBottom: 14 }}><Icon name="check" size={16} />{done}</div>}
      <div className="det-grid">
        {items?.map((d) => (
          <DetectionCard key={d.id} d={d} onChange={replace}
                         onDelete={(id) => { setItems((xs) => xs?.filter((x) => x.id !== id) ?? null); api.stats().then(setStats); }} />
        ))}
      </div>
      {erasing && (
        <DeleteAll status={tab} label={TABS.find((t) => t.key === tab)!.label} count={count(tab)}
                   onClose={() => setErasing(false)}
                   onDone={(r) => { setErasing(false); setDone(`Deleted ${r.deleted} alerts and ${r.files} photo files from disk.`); load(); window.dispatchEvent(new Event("findback:reviewed")); }} />
      )}
    </>
  );
}

/** Confirmation dialog: the user must type DELETE. Erases the alerts AND their photos on disk. */
function DeleteAll({ status, label, count, onClose, onDone }: {
  status: string; label: string; count: number; onClose: () => void; onDone: (r: { deleted: number; files: number }) => void;
}) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const all = !status;

  const go = async () => {
    setBusy(true);
    setError("");
    try {
      onDone(await api.deleteDetections(status));
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };

  return (
    <Modal title={all ? "Delete ALL alerts" : `Delete all "${label}" alerts`} onClose={onClose}>
      <div className="notice warn" style={{ marginBottom: 14 }}>
        <Icon name="trash" size={16} />
        <div>
          This permanently deletes <b>{count} alert{count === 1 ? "" : "s"}</b> and their photos (camera snapshot and face crop) from the
          database <b>and from the disk</b>.{all && <> Any leftover file in the snapshots folder is erased too.</>} This cannot be undone.
          <br />The watch-list people and their reference photos are <b>not</b> touched.
        </div>
      </div>
      <label className="field">Type <b>DELETE</b> to confirm
        <input autoFocus value={text} onChange={(e) => setText(e.target.value)} placeholder="DELETE" />
      </label>
      {error && <p className="error">{error}</p>}
      <div className="form-actions">
        <button type="button" className="secondary" onClick={onClose}>Cancel</button>
        <button className="danger" disabled={text !== "DELETE" || busy} onClick={go}>
          <Icon name="trash" size={16} />{busy ? "Deleting…" : `Delete ${count} alert${count === 1 ? "" : "s"}`}
        </button>
      </div>
    </Modal>
  );
}
