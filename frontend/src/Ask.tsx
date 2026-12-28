import { type FormEvent, useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router";
import { type Answer, ask, type Claim, getHistory, type HistoryItem, type Me, messageOf } from "./api";
import { Sheet } from "./Sheet";
import { Shelf } from "./Shelf";

const EXAMPLES = [
  "How often should a backup generator be tested?",
  "How do we dispose of used sharps?",
  "How long do refills take?",
  "Which insurance plans do we accept?",
];

export function Ask({ me, onError }: { me: Me; onError: (problem: unknown) => void }) {
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [open, setOpen] = useState<Claim | null>(null);
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const sheet = useRef<HTMLDivElement>(null);

  useEffect(() => {
    getHistory().then(setHistory).catch(onError);
  }, [onError]);

  // "Ask again" on another page arrives here with the question.
  const { state, key } = useLocation();
  const navigate = useNavigate();
  const handled = useRef("");
  useEffect(() => {
    const sent = (state as { question?: string } | null)?.question;
    if (!sent || handled.current === key) return;
    handled.current = key;
    navigate("/ask", { replace: true });
    run(sent);
  });

  async function run(text: string) {
    if (busy || text.trim().length < 3) return;
    setQuestion(text);
    setBusy(true);
    setError("");
    try {
      const reply = await ask(text);
      setAnswer(reply);
      setOpen(reply.claims[0] ?? null);
      setHistory(await getHistory());
    } catch (problem) {
      setError(messageOf(problem));
      onError(problem);
    } finally {
      setBusy(false);
    }
  }

  function show(claim: Claim) {
    setOpen(claim);
    // On a phone the page sits below the answer, so bring it into view.
    if (window.matchMedia("(max-width: 900px)").matches) sheet.current?.scrollIntoView({ block: "start" });
  }

  const recent = [...new Set(history.map((item) => item.question))]
    .filter((text) => !EXAMPLES.includes(text))
    .slice(0, 5);

  return (
    <div className="desk">
      <section>
        {me.demo && (
          <p className="note">
            Demo mode: no AI is connected. Answers are single sentences found by matching words.
          </p>
        )}
        <form
          className="ask"
          onSubmit={(event: FormEvent) => {
            event.preventDefault();
            run(question);
          }}
        >
          <label htmlFor="question">Ask the clinic's documents</label>
          <div>
            <input
              id="question"
              value={question}
              maxLength={500}
              autoComplete="off"
              onChange={(event) => setQuestion(event.target.value)}
            />
            <button disabled={busy || question.trim().length < 3}>{busy ? "Looking" : "Ask"}</button>
          </div>
        </form>

        <div aria-live="polite" aria-busy={busy}>
          {busy && <p className="working">Finding the right pages and checking every quote</p>}
          {error && !busy && <p className="problem">{error}</p>}
          {answer && !error && !busy && <Reply answer={answer} me={me} open={open} onOpen={show} />}
        </div>

        <nav className="suggestions" aria-label="Questions to try">
          <h2>{recent.length > 0 ? "Ask again, or try one of these" : "Try one of these"}</h2>
          <ul>
            {[...recent, ...EXAMPLES].map((text) => (
              <li key={text}>
                <button className="link" disabled={busy} onClick={() => run(text)}>
                  {text}
                </button>
              </li>
            ))}
          </ul>
        </nav>
      </section>
      <div ref={sheet} className="sheet-holder">
        {!answer && <Shelf onError={onError} />}
        {open && !busy && <Sheet key={`${open.document_id}-${open.page}`} claim={open} />}
      </div>
    </div>
  );
}

interface ReplyProps {
  answer: Answer;
  me: Me;
  open: Claim | null;
  onOpen: (claim: Claim) => void;
}

function Reply({ answer, me, open, onOpen }: ReplyProps) {
  if (answer.status !== "answered") {
    return (
      <article className="reply">
        <h1>{answer.question}</h1>
        <p className={answer.status === "failed" ? "problem" : "note"}>{answer.message}</p>
        {answer.status === "no_answer" && (
          <p>Try other words, or ask a manager to add the document that covers it.</p>
        )}
      </article>
    );
  }
  return (
    <article className="reply">
      <h1>{answer.question}</h1>
      <ol>
        {answer.claims.map((claim, i) => (
          <li key={i}>
            <p>{claim.text}</p>
            <button className="source" aria-pressed={claim === open} onClick={() => onOpen(claim)}>
              {claim.title}, page {claim.page}
            </button>
            {claim.old && (
              <p className="old">
                This document is from {claim.published}. Check for a newer version before you rely on it.
              </p>
            )}
          </li>
        ))}
      </ol>
      <Copy answer={answer} />
      {!me.demo && (
        <p className="quiet">
          Written by {me.model.split("/").pop()}. Every quote was found on its page.
        </p>
      )}
      {answer.rejected > 0 && (
        <p className="quiet">
          {answer.rejected} drafted {answer.rejected === 1 ? "sentence was" : "sentences were"} left out,
          because the documents didn't back {answer.rejected === 1 ? "it" : "them"} up.
        </p>
      )}
    </article>
  );
}

/** Copies the answer with its sources, ready to paste into an email. */
function Copy({ answer }: { answer: Answer }) {
  const [label, setLabel] = useState("Copy answer and sources");
  const text = [
    answer.question,
    ...answer.claims.map((claim) => `${claim.text}\n"${claim.quote.replace(/\s+/g, " ")}"\n${claim.title}, page ${claim.page}`),
  ].join("\n\n");
  return (
    <button
      className="plain"
      onClick={() =>
        navigator.clipboard.writeText(text).then(
          () => setLabel("Copied"),
          () => setLabel("Your browser blocked copying"),
        )
      }
    >
      <span aria-live="polite">{label}</span>
    </button>
  );
}
