import { createContext, ReactNode, useCallback, useContext, useEffect, useRef, useState } from "react";
import { API_URL, getToken } from "../api";

export interface FrameHeader {
  code: string; ts: number; vfps: number; afps: number; faces: number; persons: number;
}
type Listener = (h: FrameHeader, jpeg: Blob) => void;

interface LiveStreamState {
  connected: boolean;
  /** receive frames of `code` at up to `fps`; returns the unsubscribe function */
  watch: (code: string, fps: number, cb: Listener) => () => void;
}

const Ctx = createContext<LiveStreamState | null>(null);
const NL = 10;   // "\n" separates the JSON header from the JPEG

/** ONE WebSocket for every live video on the page (wall, map popup, focus view).
 *  The server only sends the cameras someone is watching, at the highest fps asked for. */
export function LiveStreamProvider({ children }: { children: ReactNode }) {
  const ws = useRef<WebSocket | null>(null);
  const subs = useRef(new Map<string, Map<number, { fps: number; cb: Listener }>>());
  const nextId = useRef(1);
  const [connected, setConnected] = useState(false);

  const sendSubscriptions = useCallback(() => {
    const s = ws.current;
    if (!s || s.readyState !== WebSocket.OPEN) return;
    const subscribe: Record<string, number> = {};
    subs.current.forEach((m, code) => {
      if (m.size) subscribe[code] = Math.max(...Array.from(m.values(), (x) => x.fps));
    });
    s.send(JSON.stringify({ subscribe: document.hidden ? {} : subscribe }));
  }, []);

  useEffect(() => {
    let stop = false;
    let retry: number | undefined;
    const open = () => {
      const s = new WebSocket(API_URL.replace(/^http/, "ws") + `/ws/live?token=${encodeURIComponent(getToken() ?? "")}`);
      s.binaryType = "arraybuffer";
      ws.current = s;
      s.onopen = () => { setConnected(true); sendSubscriptions(); };
      s.onmessage = (e) => {
        const buf = new Uint8Array(e.data as ArrayBuffer);
        const i = buf.indexOf(NL);
        if (i < 0) return;
        const h = JSON.parse(new TextDecoder().decode(buf.subarray(0, i))) as FrameHeader;
        const listeners = subs.current.get(h.code);
        if (!listeners?.size) return;
        const jpeg = new Blob([buf.subarray(i + 1)], { type: "image/jpeg" });
        listeners.forEach((l) => l.cb(h, jpeg));
      };
      s.onclose = () => {
        setConnected(false);
        if (!stop) retry = window.setTimeout(open, 2000);
      };
    };
    open();
    const onVisibility = () => sendSubscriptions();     // hidden tab = no video traffic
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      stop = true;
      window.clearTimeout(retry);
      document.removeEventListener("visibilitychange", onVisibility);
      ws.current?.close();
    };
  }, [sendSubscriptions]);

  const watch = useCallback((code: string, fps: number, cb: Listener) => {
    const id = nextId.current++;
    if (!subs.current.has(code)) subs.current.set(code, new Map());
    subs.current.get(code)!.set(id, { fps, cb });
    sendSubscriptions();
    return () => {
      subs.current.get(code)?.delete(id);
      sendSubscriptions();
    };
  }, [sendSubscriptions]);

  return <Ctx.Provider value={{ connected, watch }}>{children}</Ctx.Provider>;
}

export function useLiveStream() {
  const c = useContext(Ctx);
  if (!c) throw new Error("useLiveStream outside LiveStreamProvider");
  return c;
}
