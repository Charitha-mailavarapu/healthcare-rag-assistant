import { type FormEvent, useCallback } from "react";
import { Link } from "react-router";
import { googleSignIn, signIn } from "./api";
import { GuestButtons, Status, useEnter } from "./Enter";
import { GoogleButton } from "./GoogleButton";
import type { SiteState } from "./site";

export function SignIn({ site: state, onDone }: { site: SiteState; onDone: () => void }) {
  const { error, busy, enter } = useEnter(onDone);
  const { site } = state;
  const onGoogle = useCallback((credential: string) => enter(() => googleSignIn(credential)), [enter]);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    enter(() => signIn(String(form.get("email")), String(form.get("password"))));
  }

  return (
    <main className="door">
      <h1>Sign in</h1>
      <Status state={state} error={error} />
      {site?.google_client_id && (
        <section>
          <GoogleButton clientId={site.google_client_id} onCredential={onGoogle} />
          <p className="quiet">
            Keeps your questions, so you can come back to them. <Link to="/privacy">What is stored</Link>
          </p>
        </section>
      )}
      {site?.guest_access && (
        <section>
          <h2>Or just look around</h2>
          <GuestButtons busy={busy} enter={enter} />
        </section>
      )}
      {site && (
        <details open={!site.guest_access && !site.google_client_id}>
          <summary>Sign in with a password</summary>
          <form onSubmit={submit}>
            <label>
              Email
              <input name="email" type="email" autoComplete="username" required />
            </label>
            <label>
              Password
              <input name="password" type="password" autoComplete="current-password" required />
            </label>
            <button disabled={busy}>{busy ? "Signing in" : "Sign in"}</button>
          </form>
        </details>
      )}
    </main>
  );
}
