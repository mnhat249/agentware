import { fakeApi } from "./fake";
import type { Api } from "./types";

declare global {
  interface Window {
    pywebview?: { api: Api };
  }
}

let ready: Promise<Api> | null = null;

/** The pywebview bridge once it is injected. Outside the app window (``npm run dev`` or
 * the screenshot tests, URL ``?fake``) a fake bridge with sample data is used instead. */
export function api(): Promise<Api> {
  if (ready) return ready;
  const fake = new URLSearchParams(window.location.search).has("fake");
  ready = new Promise<Api>((resolve) => {
    if (fake) return resolve(fakeApi);
    if (window.pywebview?.api) return resolve(window.pywebview.api);
    window.addEventListener("pywebviewready", () => resolve(window.pywebview!.api), {
      once: true,
    });
    // A plain browser never fires pywebviewready: fall back to the fake bridge.
    window.setTimeout(() => {
      if (!window.pywebview) resolve(fakeApi);
    }, 1500);
  });
  return ready;
}

export function ageLabel(hours: number): string {
  if (hours < 1) return "just now";
  if (hours < 48) return `${Math.round(hours)} h`;
  return `${Math.round(hours / 24)} d`;
}

export function timeLabel(iso: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}
