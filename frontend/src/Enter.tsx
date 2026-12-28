import { useCallback, useState } from "react";
import { type Me, messageOf, visit } from "./api";
import type { SiteState } from "./site";

/** Runs one way of signing in, and holds what the buttons need to show. */
export function useEnter(onDone: () => void) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const enter = useCallback(
    async (way: () => Promise<void>) => {
      setBusy(true);
      setError("");
      try {
        await way();
        onDone();
      } catch (problem) {
        setError(messageOf(problem));
        setBusy(false);
      }
    },
    [onDone],
  );
  return { error, busy, enter };
}

export function Status({ state, error }: { state: SiteState; error: string }) {
  if (error) {
    return (
      <p role="alert" className="problem">
        {error}
      </p>
    );
  }
  if (state.failed) {
    return (
      <p role="alert" className="problem">
        The server didn't answer. Reload the page to try again.
      </p>
    );
  }
  if (state.waking) {
    return (
      <p role="status" className="working">
        Waking the server up. This takes about a minute
      </p>
    );
  }
  return null;
}

interface GuestProps {
  busy: boolean;
  enter: (way: () => Promise<void>) => void;
}

export function GuestButtons({ busy, enter }: GuestProps) {
  const visitAs = (role: Me["role"]) => () => enter(() => visit(role));
  return (
    <>
      <div className="ways">
        <button disabled={busy} onClick={visitAs("staff")}>
          Look around as staff
        </button>
        <button className="second" disabled={busy} onClick={visitAs("manager")}>
          Look around as a manager
        </button>
      </div>
      <p className="quiet">No sign-up. Managers can see one document that staff can't.</p>
    </>
  );
}
