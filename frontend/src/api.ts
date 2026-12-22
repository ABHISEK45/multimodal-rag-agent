const API = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

export type Provider = { id: string; label: string; model: string };
export type Source = {
  number: number;
  file_name: string;
  page: number | null;
  kind: "text" | "image";
  snippet: string;
  thumbnail: string | null;
};
export type Answer = { answer: string; sources: Source[] };

/** One random id per browser, so each visitor only sees their own files. */
export function sessionId(): string {
  let id = localStorage.getItem("session_id");
  if (!id) {
    id = crypto.randomUUID();
    localStorage.setItem("session_id", id);
  }
  return id;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(API + path, init);
  } catch {
    throw new Error("Can't reach the server. It may be waking up, so try again in a minute.");
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = body?.detail;
    throw new Error(typeof detail === "string" ? detail : detail?.[0]?.msg ?? `Server error (${response.status}).`);
  }
  return body as T;
}

const json = (body: object): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const getProviders = () => request<Provider[]>("/providers");

export const listFiles = () => request<string[]>(`/files?session_id=${sessionId()}`);

export function uploadFile(file: File) {
  const form = new FormData();
  form.append("session_id", sessionId());
  form.append("file", file);
  return request<{ file_name: string; chunks: number }>("/upload", { method: "POST", body: form });
}

export const removeFile = (name: string) =>
  request<{ deleted: number }>(`/files/${encodeURIComponent(name)}?session_id=${sessionId()}`, { method: "DELETE" });

export const clearAll = () => request<{ deleted: number }>("/clear", json({ session_id: sessionId() }));

export const ask = (question: string, provider: string) =>
  request<Answer>("/ask", json({ session_id: sessionId(), question, provider }));
