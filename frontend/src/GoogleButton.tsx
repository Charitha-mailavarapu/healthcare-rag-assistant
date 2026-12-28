import { useEffect, useRef, useState } from "react";

interface GoogleId {
  initialize(options: { client_id: string; callback: (reply: { credential: string }) => void }): void;
  renderButton(place: HTMLElement, options: Record<string, string | number>): void;
}
declare global {
  interface Window {
    google?: { accounts: { id: GoogleId } };
  }
}

const SCRIPT = "https://accounts.google.com/gsi/client";
let loading: Promise<void> | null = null;

/** Only fetched on the sign-in page, so other visitors never contact Google. */
function loadGoogle(): Promise<void> {
  loading ??= new Promise<void>((resolve, reject) => {
    const script = document.createElement("script");
    script.src = SCRIPT;
    script.async = true;
    script.onload = () => resolve();
    script.onerror = () => {
      loading = null;
      script.remove();
      reject(new Error("blocked"));
    };
    document.head.append(script);
  });
  return loading;
}

interface Props {
  clientId: string;
  onCredential: (credential: string) => void;
}

/** Google draws its own button. It hands back a signed note, which the server checks. */
export function GoogleButton({ clientId, onCredential }: Props) {
  const place = useRef<HTMLDivElement>(null);
  const [blocked, setBlocked] = useState(false);

  useEffect(() => {
    let current = true;
    loadGoogle()
      .then(() => {
        const google = window.google?.accounts.id;
        if (!current || !place.current || !google) return;
        google.initialize({ client_id: clientId, callback: (reply) => onCredential(reply.credential) });
        google.renderButton(place.current, { theme: "outline", size: "large", shape: "rectangular", width: 300 });
      })
      .catch(() => current && setBlocked(true));
    return () => {
      current = false;
    };
  }, [clientId, onCredential]);

  if (blocked) return <p className="problem">Google sign-in couldn't load. An ad blocker may be stopping it.</p>;
  return <div ref={place} className="google" />;
}
