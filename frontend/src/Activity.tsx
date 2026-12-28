import { useEffect, useState } from "react";
import { type ActivityItem, getActivity } from "./api";

export const LABELS = { answered: "Answered", no_answer: "Not in the documents", failed: "Failed" };

export function Activity({ guest, onError }: { guest: boolean; onError: (problem: unknown) => void }) {
  const [items, setItems] = useState<ActivityItem[] | null>(null);
  useEffect(() => {
    getActivity().then(setItems).catch(onError);
  }, [onError]);
  const missing = items?.filter((item) => item.status === "no_answer").length ?? 0;

  return (
    <div className="wide">
      <h1>What people asked</h1>
      {guest && <p>A real manager sees everyone here. As a visitor you only see your own questions.</p>}
      {items?.length === 0 && <p>Nobody has asked anything yet.</p>}
      {items && items.length > 0 && (
        <>
          {missing > 0 && (
            <p>
              {missing} of the last {items.length} questions had no answer. They show which documents are missing.
            </p>
          )}
          <div className="table" tabIndex={0} role="region" aria-label="Questions people asked">
            <table>
              <thead>
                <tr>
                  <th>Question</th>
                  <th>Result</th>
                  <th>Who</th>
                  <th>When</th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={item.id}>
                    <td>{item.question}</td>
                    <td className={item.status}>{LABELS[item.status]}</td>
                    <td>{item.email}</td>
                    <td>{new Date(item.asked_at).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
