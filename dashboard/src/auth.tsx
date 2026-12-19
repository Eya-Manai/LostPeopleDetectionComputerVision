import { createContext, ReactNode, useContext, useState } from "react";
import { api, Role } from "./api";

interface AuthState {
  email: string | null;
  role: Role | null;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
  can: (...roles: Role[]) => boolean;
}

const Ctx = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [email, setEmail] = useState(localStorage.getItem("email"));
  const [role, setRole] = useState(localStorage.getItem("role") as Role | null);

  const login = async (e: string, p: string) => {
    const t = await api.login(e, p);
    localStorage.setItem("token", t.access_token);
    localStorage.setItem("email", t.email);
    localStorage.setItem("role", t.role);
    setEmail(t.email);
    setRole(t.role);
  };
  const logout = () => {
    localStorage.clear();
    setEmail(null);
    setRole(null);
  };
  const can = (...roles: Role[]) => role !== null && roles.includes(role);

  return <Ctx.Provider value={{ email, role, login, logout, can }}>{children}</Ctx.Provider>;
}

export function useAuth() {
  const c = useContext(Ctx);
  if (!c) throw new Error("useAuth outside AuthProvider");
  return c;
}