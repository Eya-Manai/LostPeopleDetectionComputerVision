import { ReactNode, useCallback, useEffect, useState } from "react";
import { Navigate, NavLink, Outlet, Route, Routes, useLocation } from "react-router-dom";
import { api } from "./api";
import { useAuth } from "./auth";
import { AlertCenterProvider, useAlertCenter, useOnAlert } from "./components/AlertCenter";
import Icon, { IconName } from "./components/Icon";
import { LiveStreamProvider } from "./components/LiveStream";
import { useTheme } from "./theme";
import Alerts from "./pages/Alerts";
import Cameras from "./pages/Cameras";
import Live from "./pages/Live";
import Login from "./pages/Login";
import MapPage from "./pages/Map";
import PersonDetail from "./pages/PersonDetail";
import Persons from "./pages/Persons";
import Search from "./pages/Search";
import Videos from "./pages/Videos";

function Protected({ children }: { children: ReactNode }) {
  const { role } = useAuth();
  return role ? <>{children}</> : <Navigate to="/login" replace />;
}

const NAV: { group: string; items: { to: string; label: string; icon: IconName; end?: boolean }[] }[] = [
  { group: "Monitoring", items: [
    { to: "/", label: "Alerts", icon: "bell", end: true },
    { to: "/live", label: "Live cameras", icon: "video" },
    { to: "/map", label: "Map", icon: "map" },
  ] },
  { group: "Investigation", items: [
    { to: "/persons", label: "Watch-list", icon: "users" },
    { to: "/search", label: "Search by photo", icon: "search" },
    { to: "/videos", label: "Recorded videos", icon: "film" },
  ] },
  { group: "System", items: [{ to: "/cameras", label: "Cameras", icon: "camera" }] },
];

const TITLES: [RegExp, string][] = [
  [/^\/$/, "Alerts"], [/^\/live/, "Live cameras"], [/^\/map/, "Map"], [/^\/persons\/\d+/, "Person"],
  [/^\/persons/, "Watch-list"], [/^\/search/, "Search by photo"], [/^\/videos/, "Recorded videos"], [/^\/cameras/, "Cameras"],
];

/** cameras online + alerts waiting for review, for the sidebar badge and the top bar */
function useSystemStatus() {
  const [s, setS] = useState({ online: 0, cameras: 0, toVerify: 0 });
  const load = useCallback(async () => {
    try {
      const [cams, stats] = await Promise.all([api.cameras(), api.stats()]);
      const active = cams.filter((c) => c.active);
      setS({ online: active.filter((c) => c.online).length, cameras: active.length,
             toVerify: stats.detections_by_status?.to_verify ?? 0 });
    } catch { /* offline: keep the last values */ }
  }, []);
  useEffect(() => {
    load();
    const t = window.setInterval(load, 10000);
    window.addEventListener("findback:reviewed", load);
    return () => { window.clearInterval(t); window.removeEventListener("findback:reviewed", load); };
  }, [load]);
  useOnAlert(load);
  return s;
}

function Clock() {
  const [now, setNow] = useState(new Date());
  useEffect(() => { const t = window.setInterval(() => setNow(new Date()), 1000); return () => window.clearInterval(t); }, []);
  return <span className="pill"><Icon name="clock" size={14} /><b>{now.toLocaleTimeString()}</b></span>;
}

function ThemeToggle() {
  const [theme, setTheme] = useTheme();
  const next = theme === "light" ? "dark" : "light";
  return (
    <button className="secondary sm theme-toggle" onClick={() => setTheme(next)} title={`Switch to ${next} mode`}>
      <Icon name={theme === "light" ? "moon" : "sun"} size={15} />
    </button>
  );
}

function Shell() {
  const { email, role, logout } = useAuth();
  const { connected, notificationsAllowed, enableNotifications } = useAlertCenter();
  const status = useSystemStatus();
  const { pathname } = useLocation();
  const title = TITLES.find(([re]) => re.test(pathname))?.[1] ?? "";

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-logo"><Icon name="shield" size={19} /></div>
          <div><b>FindBack</b><span>Operator console</span></div>
        </div>
        {NAV.map((g) => (
          <div key={g.group}>
            <div className="nav-group">{g.group}</div>
            {g.items.map((n) => (
              <NavLink key={n.to} to={n.to} end={n.end} className="nav-link">
                <Icon name={n.icon} />{n.label}
                {n.to === "/" && status.toVerify > 0 && <span className="count">{status.toVerify}</span>}
              </NavLink>
            ))}
          </div>
        ))}
        <div className="sidebar-foot">
          <div className="avatar">{email?.[0] ?? "?"}</div>
          <div className="who"><b title={email ?? ""}>{email}</b><span>{role}</span></div>
          <button className="icon-btn" onClick={logout} title="Sign out"><Icon name="logout" /></button>
        </div>
      </aside>

      <div className="main">
        <header className="topbar">
          <span className="crumb">FindBack / <b>{title}</b></span>
          <div className="spacer" />
          <span className="pill" title="Cameras sending video">
            <span className={`dot ${status.online === status.cameras && status.cameras ? "on" : status.online ? "warn" : "off"}`} />
            Cameras <b>{status.online}/{status.cameras}</b>
          </span>
          <span className="pill" title="Real-time alert channel">
            <span className={`dot ${connected ? "on" : "off"}`} />{connected ? "Alerts live" : "Alerts offline"}
          </span>
          {notificationsAllowed === "default" && (
            <button className="secondary sm" onClick={enableNotifications}><Icon name="bell" size={14} />Enable notifications</button>
          )}
          <Clock />
          <ThemeToggle />
        </header>
        <main className="content"><Outlet /></main>
      </div>
    </div>
  );
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      {/* one layout for every page: the alert and video WebSockets stay connected while you navigate */}
      <Route element={<Protected><LiveStreamProvider><AlertCenterProvider><Shell /></AlertCenterProvider></LiveStreamProvider></Protected>}>
        <Route path="/" element={<Alerts />} />
        <Route path="/persons" element={<Persons />} />
        <Route path="/persons/:id" element={<PersonDetail />} />
        <Route path="/videos" element={<Videos />} />
        <Route path="/search" element={<Search />} />
        <Route path="/cameras" element={<Cameras />} />
        <Route path="/live" element={<Live />} />
        <Route path="/live/:code" element={<Live />} />
        <Route path="/map" element={<MapPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" />} />
    </Routes>
  );
}
