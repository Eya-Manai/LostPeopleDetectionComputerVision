import { useCallback, useEffect, useState } from "react";
import { api, Detection } from "../api";
import DetectionCard from "../components/DetectionCard";
import { LiveAlert, useLiveAlerts } from "../components/useLiveAlerts";

const TABS = [
  { key: "to_verify", label: "To verify" },
  { key: "confirmed", label: "Confirmed" },
  { key: "rejected", label: "Rejected" },
  { key: "", label: "All" },
];

export default function Alerts() {
  const [tab, setTab] = useState("to_verify");
  const [items, setItems] = useState<Detection[]>([]);
  const [stats, setStats] = useState<Record<string, any> | null>(null);
  const [toast, setToast] = useState<LiveAlert | null>(null);

  const load = useCallback(async () => {
    setItems(await api.detections(tab ? `?status=${tab}` : ""));
    setStats(await api.stats());
  }, [tab]);

  useEffect(() => { load(); }, [load]);

  const live = useLiveAlerts((a) => {
    setToast(a);
    window.setTimeout(() => setToast(null), 8000);
    load();
  });

  const replace = (d: Detection) => setItems((xs) => xs.map((x) => (x.id === d.id ? d : x)).filter((x) => !tab || x.status === tab));
  const s = stats?.detections_by_status ?? {};

  return (
    <>
      <div className="page-head">
        <h2>Alerts</h2>
        <span className={`live ${live ? "on" : ""}`}>{live ? "live" : "offline"}</span>
      </div>

      {stats && (
        <div className="kpis">
          <div className="kpi"><b>{s.to_verify ?? 0}</b><span>to verify</span></div>
          <div className="kpi"><b>{s.confirmed ?? 0}</b><span>confirmed</span></div>
          <div className="kpi"><b>{s.rejected ?? 0}</b><span>false alarms</span></div>
          <div className="kpi"><b>{stats.review_precision != null ? `${(stats.review_precision * 100).toFixed(0)}%` : "-"}</b><span>precision (reviewed)</span></div>
          <div className="kpi"><b>{stats.persons_active}</b><span>active persons</span></div>
        </div>
      )}

      <div className="tabs">
        {TABS.map((t) => (
          <button key={t.key} className={tab === t.key ? "active" : ""} onClick={() => setTab(t.key)}>{t.label}</button>
        ))}
      </div>

      {items.length === 0 && <p className="muted">Nothing here.</p>}
      <div className="grid">{items.map((d) => <DetectionCard key={d.id} d={d} onChange={replace} />)}</div>

      {toast && (
        <div className="toast">
          New alert: <b>{toast.person_code}</b> at {toast.camera_name ?? toast.camera_code} ({(toast.score * 100).toFixed(0)}%)
        </div>
      )}
    </>
  );
}