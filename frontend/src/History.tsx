import { useEffect, useState } from "react";
import { Link } from "react-router";
import { LABELS } from "./Activity";
import { getHistory, type HistoryItem, messageOf } from "./api";

export function History({ onError }: { onError: (problem: unknown) => void }) {
  const [items, setItems] = useState<HistoryItem[] | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    getHistory()
      .then(setItems)
      .catch((problem) => {
        setError(messageOf(problem));
        onError(problem);
      });
  }, [onError]);

  return (
    <div className="wide">
      <h1>My questions</h1>
      {error && <p className="problem">{error}</p>}
      {items?.length === 0 && (
        <p>
          You haven't asked anything yet. <Link to="/ask">Ask your first question</Link>
        </p>
      )}
      <ul className="library">
        {items?.map((item) => (
          <li key={item.id}>
            <div>
              <h2>{item.question}</h2>
              <p className="quiet">
                {LABELS[item.status]}, {new Date(item.asked_at).toLocaleString()}
              </p>
            </div>
            <div className="actions">
              <Link to="/ask" state={{ question: item.question }} aria-label={`Ask again: ${item.question}`}>
                Ask again
              </Link>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
