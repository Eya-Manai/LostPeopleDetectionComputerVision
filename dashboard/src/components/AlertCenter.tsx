import { createContext, ReactNode, useCallback, useContext, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { fileUrl } from "../api";
import Icon from "./Icon";
import { LiveAlert, useLiveAlerts } from "./useLiveAlerts";

const FLASH_MS = 15000;      // a camera stays "alerting" (red) this long after an alert
const TOAST_MS = 12000;

interface AlertCenterState {
  connected: boolean;
  /** camera_code -> time of its last alert (for the red flashing tiles / map pins) */
  alertingCameras: Record<string, number>;
  isAlerting: (cameraCode: string) => boolean;
  /** run `cb` on every new alert; returns the unsubscribe function */
  subscribe: (cb: (a: LiveAlert) => void) => () => void;
  notificationsAllowed: NotificationPermission | "unsupported";
  enableNotifications: () => void;
}

const Ctx = createContext<AlertCenterState | null>(null);

function beep() {
  try {
    const ctx = new AudioContext();
    [0, 0.25].forEach((t) => {
      const o = ctx.createOscillator();
      const g = ctx.createGain();
      o.frequency.value = 880;
      g.gain.setValueAtTime(0.15, ctx.currentTime + t);
      g.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + t + 0.2);
      o.connect(g).connect(ctx.destination);
      o.start(ctx.currentTime + t);
      o.stop(ctx.currentTime + t + 0.2);
    });
  } catch { /* audio blocked until the user clicks somewhere: fine */ }
}

/** One WebSocket for the whole dashboard: toasts, sound, desktop notifications, red cameras. */
export function AlertCenterProvider({ children }: { children: ReactNode }) {
  const navigate = useNavigate();
  const subs = useRef(new Set<(a: LiveAlert) => void>());
  const [toasts, setToasts] = useState<LiveAlert[]>([]);
  const [alertingCameras, setAlerting] = useState<Record<string, number>>({});
  const [, setTick] = useState(0);
  const [perm, setPerm] = useState<NotificationPermission | "unsupported">(
    "Notification" in window ? Notification.permission : "unsupported");

  const dismiss = (id: string) => setToasts((ts) => ts.filter((t) => t.id !== id));

  const connected = useLiveAlerts((a) => {
    setToasts((ts) => [a, ...ts].slice(0, 4));
    window.setTimeout(() => dismiss(a.id), TOAST_MS);
    setAlerting((m) => ({ ...m, [a.camera_code]: Date.now() }));
    beep();
    if ("Notification" in window && Notification.permission === "granted") {
      const n = new Notification(`ALERT: ${a.full_name ?? a.person_code}`, {
        body: `${a.camera_name ?? a.camera_code}${a.address ? ` (${a.address})` : ""} · ${(a.score * 100).toFixed(0)}% match`,
        icon: a.face_crop_path ? fileUrl(a.face_crop_path) : undefined,
        tag: a.id,
      });
      n.onclick = () => { window.focus(); navigate(`/live/${a.camera_code}`); };
    }
    subs.current.forEach((cb) => cb(a));
  });

  // re-render once a second while cameras are flashing, so they stop flashing on time
  const anyAlerting = Object.values(alertingCameras).some((t) => Date.now() - t < FLASH_MS);
  useEffect(() => {
    if (!anyAlerting) return;
    const t = window.setInterval(() => setTick((x) => x + 1), 1000);
    return () => window.clearInterval(t);
  }, [anyAlerting]);

  const isAlerting = useCallback(
    (code: string) => Date.now() - (alertingCameras[code] ?? 0) < FLASH_MS, [alertingCameras]);
  const subscribe = useCallback((cb: (a: LiveAlert) => void) => {
    subs.current.add(cb);
    return () => { subs.current.delete(cb); };
  }, []);
  const enableNotifications = () => {
    if ("Notification" in window) Notification.requestPermission().then(setPerm);
  };

  return (
    <Ctx.Provider value={{ connected, alertingCameras, isAlerting, subscribe,
                           notificationsAllowed: perm, enableNotifications }}>
      {children}
      <div className="toasts">
        {toasts.map((a) => (
          <div key={a.id} className="toast-card">
            {a.face_crop_path ? <img src={fileUrl(a.face_crop_path)} alt="" /> : <div className="thumb empty"><Icon name="scan" /></div>}
            <div className="toast-body">
              <div className="toast-title"><Icon name="bell" size={15} />{a.full_name ?? a.person_code}</div>
              <div><span className={`chip ${a.category}`}>{a.category}</span> <span className="muted">{a.person_code}</span></div>
              <div className="muted">
                <Icon name="pin" size={12} className="inline" /> {a.camera_name ?? a.camera_code} · {new Date(a.detected_at).toLocaleTimeString()}
                {" · "}{(a.score * 100).toFixed(0)}% match
              </div>
              <div className="toast-actions">
                <button className="sm" onClick={() => { navigate(`/live/${a.camera_code}`); dismiss(a.id); }}><Icon name="video" size={14} />Watch</button>
                <button className="sm secondary" onClick={() => { navigate("/"); dismiss(a.id); }}>Review</button>
              </div>
            </div>
            <button className="icon-btn" onClick={() => dismiss(a.id)} aria-label="Dismiss"><Icon name="x" size={15} /></button>
          </div>
        ))}
      </div>
    </Ctx.Provider>
  );
}

export function useAlertCenter() {
  const c = useContext(Ctx);
  if (!c) throw new Error("useAlertCenter outside AlertCenterProvider");
  return c;
}

/** Call `cb` on every live alert while the component is mounted. */
export function useOnAlert(cb: (a: LiveAlert) => void) {
  const { subscribe } = useAlertCenter();
  const ref = useRef(cb);
  ref.current = cb;
  useEffect(() => subscribe((a) => ref.current(a)), [subscribe]);
}
