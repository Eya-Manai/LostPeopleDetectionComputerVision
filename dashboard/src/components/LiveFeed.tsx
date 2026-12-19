import { useEffect, useRef, useState } from "react";
import Icon from "./Icon";
import { FrameHeader, useLiveStream } from "./LiveStream";

interface Props {
  code: string;
  name?: string | null;
  fps?: number;              // max frames per second asked from the server
  alerting?: boolean;        // red flashing frame: someone of the watch-list was just seen here
  compact?: boolean;         // smaller overlay (wall tiles, map popup)
  onClick?: () => void;
  fullscreenButton?: boolean;
}

const NO_SIGNAL_MS = 4000;

/** CCTV-style live view: frames come from the shared WebSocket and are drawn on a canvas. */
export default function LiveFeed({ code, name, fps = 15, alerting, compact, onClick, fullscreenButton }: Props) {
  const { watch, connected } = useLiveStream();
  const box = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [info, setInfo] = useState<FrameHeader | null>(null);
  const [lastAt, setLastAt] = useState(0);
  const [, tick] = useState(0);

  useEffect(() => {
    let newest = 0;
    let shownFps = 0;
    let lastFrame = 0;
    let lastInfo = 0;
    const off = watch(code, fps, async (h, jpeg) => {
      const bmp = await createImageBitmap(jpeg);
      if (h.ts < newest) { bmp.close(); return; }        // decoded out of order: drop
      newest = h.ts;
      const c = canvas.current;
      if (c) {
        if (c.width !== bmp.width || c.height !== bmp.height) { c.width = bmp.width; c.height = bmp.height; }
        c.getContext("2d")!.drawImage(bmp, 0, 0);
      }
      bmp.close();
      const now = performance.now();
      if (lastFrame) shownFps = 0.85 * shownFps + 0.15 * (1000 / (now - lastFrame));
      lastFrame = now;
      if (now - lastInfo > 500) {                       // overlay text: 2 updates/s is plenty
        lastInfo = now;
        setInfo({ ...h, vfps: shownFps });
        setLastAt(Date.now());
      }
    });
    const t = window.setInterval(() => tick((x) => x + 1), 1000);   // re-check "no signal"
    return () => { off(); window.clearInterval(t); };
  }, [code, fps, watch]);

  const live = !!info && Date.now() - lastAt < NO_SIGNAL_MS;
  const fullscreen = (e: React.MouseEvent) => {
    e.stopPropagation();
    if (document.fullscreenElement) document.exitFullscreen();
    else box.current?.requestFullscreen();
  };

  return (
    <div ref={box} className={`feed ${compact ? "compact" : ""} ${alerting ? "alerting" : ""} ${onClick ? "clickable" : ""}`}
         onClick={onClick}>
      <canvas ref={canvas} className={live ? "" : "hidden"} />
      {!live && (
        <div className="feed-off">
          <Icon name="video" size={compact ? 22 : 32} />
          <b>{connected ? "NO SIGNAL" : "CONNECTING..."}</b>
          <span>{connected ? `${code}: camera worker not sending video` : "live stream connection lost, retrying"}</span>
        </div>
      )}
      <div className="feed-top">
        <span className="feed-name"><b>{code}</b>{name ? <span> · {name}</span> : null}</span>
        <span className={`feed-rec ${live ? "on" : ""}`}><i />{live ? "LIVE" : "OFFLINE"}</span>
      </div>
      {live && info && (
        <div className="feed-bottom">
          <span>{new Date(info.ts * 1000).toLocaleTimeString()}</span>
          <span className="feed-stats">
            <span title="people in view"><Icon name="users" size={12} /> {info.persons}</span>
            <span title="faces in view"><Icon name="scan" size={12} /> {info.faces}</span>
            {!compact && <span title="video / AI analysis frames per second">{info.vfps.toFixed(0)} fps · AI {info.afps.toFixed(0)}/s</span>}
          </span>
        </div>
      )}
      {fullscreenButton && (
        <button className="feed-fs icon-btn" onClick={fullscreen} title="Full screen"><Icon name="expand" /></button>
      )}
    </div>
  );
}
