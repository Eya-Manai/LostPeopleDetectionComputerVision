import { FormEvent, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import photo from "../assets/login-camera.jpg";
import { useAuth } from "../auth";
import Icon from "../components/Icon";

function useClock() {
  const [now, setNow] = useState(new Date());
  useEffect(() => { const t = window.setInterval(() => setNow(new Date()), 1000); return () => window.clearInterval(t); }, []);
  return now;
}

export default function Login() {
  const { login } = useAuth();
  const nav = useNavigate();
  const now = useClock();
  const [email, setEmail] = useState("admin@findback.local");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await login(email, password);
      nav("/");
    } catch (err) {
      const m = (err as Error).message;
      setError(/401|incorrect|invalid|unauthor/i.test(m) ? "Wrong email or password." : m);
      setBusy(false);
    }
  };

  return (
    <div className="login">
      <div className="login-art" style={{ backgroundImage: `url(${photo})` }}>
        <div className="brand">
          <div className="brand-logo"><Icon name="shield" size={19} /></div>
          <div><b>FindBack</b><span>Operator console</span></div>
        </div>
        <div className="login-hud">
          <span className="rec"><i />LIVE</span>
          <span>CAM04 · Medina</span>
          <span>{now.toLocaleTimeString()}</span>
        </div>

        <h2>Find missing people <em>faster</em>,<br />with a human in the loop.</h2>
        <p>Every camera detects people and faces in real time and compares them with the watch-list.
          A match is only acted on after an operator verifies it.</p>
        <div className="login-features">
          <div><Icon name="scan" size={18} /><b>Real-time detection</b><span>People &amp; faces, 15 fps</span></div>
          <div><Icon name="bell" size={18} /><b>Instant alerts</b><span>Sound + notification</span></div>
          <div><Icon name="route" size={18} /><b>Last-seen trail</b><span>Every sighting on the map</span></div>
        </div>
      </div>

      <div className="login-form">
        <form className="login-card" onSubmit={submit}>
          <div>
            <div className="brand-logo"><Icon name="shield" size={22} /></div>
            <h1>Welcome back</h1>
            <p className="muted" style={{ margin: 0 }}>Sign in to the operator console.</p>
          </div>

          <label className="field">Email
            <div className="input-icon">
              <Icon name="mail" size={16} />
              <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" required />
            </div>
          </label>
          <label className="field">Password
            <div className="input-icon">
              <Icon name="lock" size={16} />
              <input type={show ? "text" : "password"} value={password} onChange={(e) => setPassword(e.target.value)}
                     autoFocus autoComplete="current-password" required placeholder="••••••••" />
              <button type="button" className="peek" onClick={() => setShow(!show)} title={show ? "Hide password" : "Show password"}>
                <Icon name={show ? "x" : "eye"} size={16} />
              </button>
            </div>
          </label>

          {error && <div className="login-error"><Icon name="x" size={16} />{error}</div>}

          <button type="submit" disabled={busy}>
            {busy ? <><span className="spin" />Signing in…</> : <>Sign in<Icon name="right" size={16} /></>}
          </button>

          <div className="login-foot"><Icon name="lock" size={14} />Restricted access · every review is logged</div>
        </form>
      </div>
    </div>
  );
}
