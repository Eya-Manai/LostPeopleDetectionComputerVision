import { ReactNode } from "react";
import { Navigate, NavLink, Route, Routes } from "react-router-dom";
import { useAuth } from "./auth";
import Alerts from "./pages/Alerts";
import Cameras from "./pages/Cameras";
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

function Layout({ children }: { children: ReactNode }) {
  const { email, role, logout } = useAuth();
  return (
    <div className="layout">
      <nav>
        <div className="brand">FindBack</div>
        <NavLink to="/" end>Alerts</NavLink>
        <NavLink to="/persons">Watch-list</NavLink>
        <NavLink to="/videos">Videos</NavLink>
        <NavLink to="/search">Search photo</NavLink>
        <NavLink to="/cameras">Cameras</NavLink>
        <NavLink to="/map">Map</NavLink>
        <div className="user">
          <span>{email}</span><span className="muted">{role}</span>
          <button className="link" onClick={logout}>Sign out</button>
        </div>
      </nav>
      <main>{children}</main>
    </div>
  );
}

export default function App() {
  const page = (el: ReactNode) => <Protected><Layout>{el}</Layout></Protected>;
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/" element={page(<Alerts />)} />
      <Route path="/persons" element={page(<Persons />)} />
      <Route path="/persons/:id" element={page(<PersonDetail />)} />
      <Route path="/videos" element={page(<Videos />)} />
      <Route path="/search" element={page(<Search />)} />
      <Route path="/cameras" element={page(<Cameras />)} />
      <Route path="/map" element={page(<MapPage />)} />
      <Route path="*" element={<Navigate to="/" />} />
    </Routes>
  );
}