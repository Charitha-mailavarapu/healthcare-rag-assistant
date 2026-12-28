import { Link } from "react-router";
import { GuestButtons, Status, useEnter } from "./Enter";
import type { SiteState } from "./site";

export function Home({ site, active, onDone }: { site: SiteState; active: boolean; onDone: () => void }) {
  const { error, busy, enter } = useEnter(onDone);
  return (
    <main className="front">
      <section>
        <h1>Ask the clinic's rulebook. See the exact line that answers.</h1>
        <p className="lead">
          Answers come only from the documents, including real CDC, HHS and OSHA guides. If they don't cover it,
          you are told so.
        </p>
        {active ? (
          <Link className="button" to="/ask">
            Ask a question
          </Link>
        ) : (
          <>
            {site.site?.guest_access && <GuestButtons busy={busy} enter={enter} />}
            {site.site && !site.site.guest_access && (
              <Link className="button" to="/signin">
                Sign in
              </Link>
            )}
            <Status state={site} error={error} />
          </>
        )}
      </section>
      <Sample />
    </main>
  );
}

/** A real question and the real sentence from page 20 of the CDC toolkit. */
function Sample() {
  return (
    <figure className="sample">
      <figcaption>How often should a backup generator be tested?</figcaption>
      <blockquote>
        <p>Clean the interior of each unit as needed to discourage bacterial and fungal growth.</p>
        <p>
          <mark>Test any backup generator quarterly and have it serviced annually.</mark>
        </p>
        <cite>CDC Vaccine Storage and Handling Toolkit, page 20</cite>
      </blockquote>
    </figure>
  );
}
