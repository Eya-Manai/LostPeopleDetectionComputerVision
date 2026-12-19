import "leaflet/dist/leaflet.css";
import { useEffect, useState } from "react";
import { CircleMarker, MapContainer, Popup, TileLayer } from "react-leaflet";
import { api, Camera, Detection } from "../api";

/** Cameras on a map; circle size = number of sightings, red = unreviewed alerts. */
export default function MapPage() {
  const [cams, setCams] = useState<Camera[]>([]);
  const [dets, setDets] = useState<Detection[]>([]);

  useEffect(() => {
    api.cameras().then(setCams);
    api.detections("?limit=500").then(setDets);
  }, []);

  const located = cams.filter((c) => c.lat != null && c.lon != null);
  const center: [number, number] = located.length ? [located[0].lat!, located[0].lon!] : [36.8065, 10.1815];

  return (
    <>
      <div className="page-head"><h2>Map</h2></div>
      <MapContainer center={center} zoom={12} className="map">
        <TileLayer attribution="&copy; OpenStreetMap contributors" url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
        {located.map((c) => {
          const here = dets.filter((d) => d.camera_id === c.id);
          const pending = here.filter((d) => d.status === "to_verify").length;
          return (
            <CircleMarker key={c.id} center={[c.lat!, c.lon!]} radius={8 + Math.min(20, here.length * 2)}
                          pathOptions={{ color: pending ? "#d64545" : "#2f6fde", fillOpacity: 0.45 }}>
              <Popup>
                <b>{c.camera_code}</b> - {c.name}<br />{c.address}<br />
                {here.length} sightings, {pending} to verify
                <ul>
                  {here.slice(0, 5).map((d) => (
                    <li key={d.id}>{d.person_code} - {new Date(d.detected_at).toLocaleString()}</li>
                  ))}
                </ul>
              </Popup>
            </CircleMarker>
          );
        })}
      </MapContainer>
    </>
  );
}