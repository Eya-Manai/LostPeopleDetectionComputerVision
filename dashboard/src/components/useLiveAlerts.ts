import { useEffect, useRef, useState } from "react";
import { API_URL, getToken } from "../api";

export interface LiveAlert {
  id: string; person_id: number; person_code: string; full_name: string | null; category: string;
  camera_code: string; camera_name: string | null; address: string | null;
  lat: number | null; lon: number | null; score: number; hits: number; detected_at: string;
  snapshot_path: string; face_crop_path: string | null; status: string;
}

export function useLiveAlerts(onAlert: (a: LiveAlert) => void) {
  const [connected, setConnected] = useState(false);
  const cb = useRef(onAlert);
  cb.current = onAlert;

  useEffect(() => {
    let ws: WebSocket | null = null;
    let stop = false;
    let ping: number | undefined;
    let retry: number | undefined;

    const open = () => {
      const url = API_URL.replace(/^http/, "ws") + `/ws/alerts?token=${encodeURIComponent(getToken() ?? "")}`;
      ws = new WebSocket(url);
      ws.onopen = () => {
        setConnected(true);
        ping = window.setInterval(() => ws?.readyState === 1 && ws.send("ping"), 25000);
      };
      ws.onmessage = (e) => cb.current(JSON.parse(e.data));
      ws.onclose = () => {
        setConnected(false);
        window.clearInterval(ping);
        if (!stop) retry = window.setTimeout(open, 3000);
      };
    };
    open();
    return () => {
      stop = true;
      window.clearInterval(ping);
      window.clearTimeout(retry);
      ws?.close();
    };
  }, []);

  return connected;
}