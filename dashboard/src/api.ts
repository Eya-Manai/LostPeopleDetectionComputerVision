// Thin typed client for the FindBack API gateway.
export const API_URL = (import.meta.env.VITE_API_URL as string | undefined) ?? "http://localhost:8000";

export type Role = "admin" | "operator" | "viewer";

export interface Photo { id: number; file_path: string; quality: number | null; created_at: string }
export interface Person {
  id: number; person_code: string; category: "missing" | "wanted"; full_name: string | null;
  birth_year: number | null; reason: string | null; last_seen_place: string | null; notes: string | null;
  status: "active" | "found" | "closed"; valid_until: string | null; consent_path: string | null;
  created_at: string; photos: Photo[];
}
export interface Camera {
  id: number; camera_code: string; name: string | null; address: string | null;
  lat: number | null; lon: number | null; source_url: string | null; active: boolean; online: boolean;
}
export interface Detection {
  id: string; person_id: number; person_code: string; full_name: string | null; category: string;
  camera_id: number; camera_code: string; camera_name: string | null; address: string | null;
  lat: number | null; lon: number | null; score: number; hits: number; snapshot_path: string;
  face_crop_path: string | null; reference_photo_path: string | null; detected_at: string;
  status: "to_verify" | "confirmed" | "rejected"; review_note: string | null; reviewed_at: string | null;
}
export interface VideoJob {
  id: string; filename: string; camera_code: string; start_time: string; status: string;
  progress: number; frames: number; faces: number;
}
export interface SearchFace {
  bbox: number[]; quality: number;
  hits: { person_id: number; person_code: string; full_name: string | null; similarity: number; is_match: boolean }[];
}

export const getToken = () => localStorage.getItem("token");

export function fileUrl(rel: string | null | undefined): string {
  return rel ? `${API_URL}/files/${rel}?token=${encodeURIComponent(getToken() ?? "")}` : "";
}

/** Latest analysed frame of a camera (boxes drawn by the camera worker). null = camera not streaming. */
export async function fetchLiveFrame(code: string, signal?: AbortSignal):
  Promise<{ blob: Blob; faces: number; persons: number } | null> {
  const res = await fetch(`${API_URL}/cameras/${encodeURIComponent(code)}/frame.jpg`, {
    headers: { Authorization: `Bearer ${getToken() ?? ""}` }, cache: "no-store", signal,
  });
  if (res.status !== 200) return null;
  return {
    blob: await res.blob(),
    faces: Number(res.headers.get("X-Faces") ?? 0),
    persons: Number(res.headers.get("X-Persons") ?? 0),
  };
}

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init.body && !(init.body instanceof FormData) && !(init.body instanceof URLSearchParams)) {
    headers.set("Content-Type", "application/json");
  }
  const res = await fetch(`${API_URL}${path}`, { ...init, headers });
  if (res.status === 401 && path !== "/auth/login") {
    localStorage.removeItem("token");
    window.location.href = "/login";
  }
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const body = await res.json();
      msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch { /* not json */ }
    throw new ApiError(res.status, msg);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

const json = (body: unknown) => JSON.stringify(body);
const form = (fields: Record<string, string | Blob>) => {
  const fd = new FormData();
  Object.entries(fields).forEach(([k, v]) => fd.append(k, v));
  return fd;
};

export const api = {
  login: (email: string, password: string) =>
    request<{ access_token: string; role: Role; email: string }>("/auth/login", {
      method: "POST", body: new URLSearchParams({ username: email, password }),
    }),

  persons: (q = "") => request<Person[]>(`/persons${q}`),
  person: (id: number) => request<Person>(`/persons/${id}`),
  createPerson: (p: Partial<Person>) => request<Person>("/persons", { method: "POST", body: json(p) }),
  updatePerson: (id: number, p: Partial<Person>) => request<Person>(`/persons/${id}`, { method: "PATCH", body: json(p) }),
  deletePerson: (id: number) => request<void>(`/persons/${id}`, { method: "DELETE" }),
  addPhoto: (id: number, f: File) => request<Photo>(`/persons/${id}/photos`, { method: "POST", body: form({ file: f }) }),
  deletePhoto: (id: number, photoId: number) => request<void>(`/persons/${id}/photos/${photoId}`, { method: "DELETE" }),
  uploadConsent: (id: number, f: File) => request<Person>(`/persons/${id}/consent`, { method: "POST", body: form({ file: f }) }),

  cameras: () => request<Camera[]>("/cameras"),
  createCamera: (c: Partial<Camera>) => request<Camera>("/cameras", { method: "POST", body: json(c) }),
  updateCamera: (c: Camera) => {
    const { id, online: _online, ...body } = c;     // PUT expects the full CameraIn
    return request<Camera>(`/cameras/${id}`, { method: "PUT", body: json(body) });
  },

  detections: (q = "") => request<Detection[]>(`/detections${q}`),
  /** Erase alerts and their photos. No status = every alert + the whole snapshots folder. */
  deleteDetections: (status = "") =>
    request<{ deleted: number; files: number }>(`/detections${status ? `?status=${status}` : ""}`, { method: "DELETE" }),
  deleteDetection: (id: string) => request<void>(`/detections/${id}`, { method: "DELETE" }),
  stats: () => request<Record<string, any>>("/detections/stats"),
  review: (id: string, status: "confirmed" | "rejected", note: string, markFound: boolean) =>
    request<Detection>(`/detections/${id}/review`, {
      method: "POST", body: json({ status, note: note || null, mark_person_found: markFound }),
    }),

  uploadVideo: (f: File, camera_code: string, start_time: string) =>
    request<VideoJob>("/videos", { method: "POST", body: form({ file: f, camera_code, start_time }) }),
  videoJobs: () => request<VideoJob[]>("/videos"),

  searchPhoto: (f: File) => request<SearchFace[]>("/search/photo", { method: "POST", body: form({ file: f }) }),
};