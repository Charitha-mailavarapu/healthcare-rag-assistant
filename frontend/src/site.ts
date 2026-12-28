import { useEffect, useState } from "react";
import { getSite, type Site } from "./api";

export interface SiteState {
  site: Site | null;
  /** The free server sleeps when nobody visits, and takes about a minute to start. */
  waking: boolean;
  failed: boolean;
}

const TRIES = 40;
const PAUSE = 3000;

/** Asks what sign-in choices there are, and keeps asking while the server wakes up. */
export function useSite(): SiteState {
  const [state, setState] = useState<SiteState>({ site: null, waking: false, failed: false });
  useEffect(() => {
    let current = true;
    let timer = 0;
    const slow = window.setTimeout(() => current && setState((s) => (s.site ? s : { ...s, waking: true })), 2500);
    const attempt = (left: number) =>
      getSite()
        .then((site) => current && setState({ site, waking: false, failed: false }))
        .catch(() => {
          if (!current) return;
          if (left === 0) setState({ site: null, waking: false, failed: true });
          else timer = window.setTimeout(() => attempt(left - 1), PAUSE);
        });
    attempt(TRIES);
    return () => {
      current = false;
      window.clearTimeout(timer);
      window.clearTimeout(slow);
    };
  }, []);
  return state;
}
