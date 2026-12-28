export type AnswerStatus = "answered" | "no_answer" | "failed";
export type Audience = "everyone" | "managers";

export interface Me {
  email: string;
  guest: boolean;
  can_delete: boolean;
  role: "staff" | "manager";
  demo: boolean;
  model: string;
}

export interface Claim {
  text: string;
  quote: string;
  document_id: string;
  title: string;
  published: number | null;
  old: boolean;
  page: number;
  start: number;
  end: number;
}

export interface Answer {
  question: string;
  status: AnswerStatus;
  message: string;
  claims: Claim[];
  rejected: number;
  milliseconds: number;
}

export interface PageText {
  title: string;
  number: number;
  page_count: number;
  text: string;
}

export interface LibraryItem {
  id: string;
  title: string;
  filename: string;
  audience: Audience;
  status: "processing" | "ready" | "failed";
  problem: string;
  page_count: number;
  published: number | null;
}

export interface HistoryItem {
  id: number;
  asked_at: string;
  question: string;
  status: AnswerStatus;
}

export interface ActivityItem extends HistoryItem {
  email: string;
  claims: number;
  rejected: number;
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

export const messageOf = (problem: unknown) =>
  problem instanceof ApiError ? problem.message : "Something went wrong. Try again.";

export interface Site {
  guest_access: boolean;
  google_client_id: string;
}

// Empty when the API is on the same address. Set when the front end is hosted on its own.
const API = (import.meta.env.VITE_API_URL ?? "").trim().replace(/\/+$/, "");
const UNREACHABLE = API
  ? "The server can't be reached. It may be waking up, so try again in a minute."
  : "The server can't be reached. Check that it is running.";

const KEY = "rag-token";
let token = sessionStorage.getItem(KEY);

export const signedIn = () => token !== null;

export function signOut() {
  token = null;
  sessionStorage.removeItem(KEY);
}

async function send(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  let response: Response;
  try {
    response = await fetch(`${API}/api${path}`, { ...init, headers });
  } catch {
    throw new ApiError(UNREACHABLE, 0);
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = typeof body?.detail === "string" ? body.detail : "Check what you entered and try again.";
    throw new ApiError(detail, response.status);
  }
  return response;
}

const sendJson = (path: string, body: unknown) =>
  send(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

const get = async <T>(path: string) => (await (await send(path)).json()) as T;

async function enter(response: Response) {
  token = ((await response.json()) as { access_token: string }).access_token;
  sessionStorage.setItem(KEY, token);
}

export async function signIn(email: string, password: string) {
  const form = new URLSearchParams({ username: email, password });
  await enter(await send("/login", { method: "POST", body: form }));
}

export async function visit(role: Me["role"]) {
  await enter(await sendJson("/guest", { role }));
}

export async function googleSignIn(credential: string) {
  await enter(await sendJson("/google", { credential }));
}

export async function deleteAccount() {
  await send("/me", { method: "DELETE" });
  signOut();
}

export const getSite = () => get<Site>("/site");
export const getMe = () => get<Me>("/me");
export const getHistory = () => get<HistoryItem[]>("/history");
export const getActivity = () => get<ActivityItem[]>("/activity");
export const getLibrary = () => get<LibraryItem[]>("/documents");
export const getPage = (id: string, page: number) => get<PageText>(`/documents/${id}/pages/${page}`);
export const removeDocument = (id: string) => send(`/documents/${id}`, { method: "DELETE" });
export const addDocument = (form: FormData) => send("/documents", { method: "POST", body: form });

export async function ask(question: string) {
  return (await (await sendJson("/ask", { question })).json()) as Answer;
}

/** The file needs a sign-in, so a plain link can't open it. Opens the tab first, or browsers block it. */
export async function openOriginal(id: string, page: number) {
  const tab = window.open("", "_blank");
  try {
    const url = URL.createObjectURL(await (await send(`/documents/${id}/file`)).blob());
    if (tab) tab.location.href = `${url}#page=${page}`;
    setTimeout(() => URL.revokeObjectURL(url), 60_000);
  } catch (problem) {
    tab?.close();
    throw problem;
  }
}
