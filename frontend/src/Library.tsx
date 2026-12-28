import { type FormEvent, useCallback, useEffect, useState } from "react";
import { addDocument, getLibrary, type LibraryItem, type Me, messageOf, openOriginal, removeDocument } from "./api";

export function Library({ me, onError }: { me: Me; onError: (problem: unknown) => void }) {
  const [items, setItems] = useState<LibraryItem[] | null>(null);
  const [error, setError] = useState("");
  const manager = me.role === "manager" && !me.guest;

  const report = useCallback(
    (problem: unknown) => {
      setError(messageOf(problem));
      onError(problem);
    },
    [onError],
  );
  const load = useCallback(() => getLibrary().then(setItems).catch(report), [report]);

  useEffect(() => {
    load();
  }, [load]);

  const working = items?.some((item) => item.status === "processing") ?? false;
  useEffect(() => {
    if (!working) return;
    const timer = setInterval(load, 1500);
    return () => clearInterval(timer);
  }, [working, load]);

  async function remove(item: LibraryItem) {
    if (!window.confirm(`Delete "${item.title}"? Its answers will stop working. This can't be undone.`)) return;
    setError("");
    await removeDocument(item.id).catch(report);
    load();
  }

  return (
    <div className="wide">
      <h1>Documents</h1>
      {me.guest && <p>You are visiting, so you can open every file you see but not add or delete any.</p>}
      {manager && <AddForm onAdded={load} onError={report} />}
      {error && (
        <p role="alert" className="problem">
          {error}
        </p>
      )}
      {items?.length === 0 && (
        <p>{manager ? "Nothing here yet. Add the first file above." : "No documents have been added yet."}</p>
      )}
      <ul className="library">
        {items?.map((item) => (
          <li key={item.id}>
            <div>
              <h2>{item.title}</h2>
              {item.status === "ready" && (
                <p className="quiet">
                  {item.page_count} {item.page_count === 1 ? "page" : "pages"}
                  {item.published && `, from ${item.published}`}
                  {item.audience === "managers" && ", managers only"}
                </p>
              )}
              {item.status === "processing" && <p className="quiet">Reading the file</p>}
              {item.status === "failed" && <p className="problem">{item.problem}</p>}
            </div>
            <div className="actions">
              <button className="plain" onClick={() => openOriginal(item.id, 1).catch(report)}>
                Open
              </button>
              {manager && (
                <button className="plain" aria-label={`Delete ${item.title}`} onClick={() => remove(item)}>
                  Delete
                </button>
              )}
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}

function AddForm({ onAdded, onError }: { onAdded: () => void; onError: (problem: unknown) => void }) {
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    setBusy(true);
    try {
      const data = new FormData(form);
      if (!data.get("published")) data.delete("published");
      await addDocument(data);
      form.reset();
      onAdded();
    } catch (problem) {
      onError(problem);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="add" onSubmit={submit}>
      <label>
        File (PDF or text)
        <input name="file" type="file" accept=".pdf,.txt,.md" required />
      </label>
      <label>
        Title
        <input name="title" maxLength={200} required />
      </label>
      <label>
        Year published
        <input name="published" type="number" min={1900} max={2100} placeholder="Optional" />
      </label>
      <label>
        Who can see it
        <select name="audience" defaultValue="everyone">
          <option value="everyone">Everyone</option>
          <option value="managers">Managers only</option>
        </select>
      </label>
      <button disabled={busy}>{busy ? "Adding" : "Add document"}</button>
      <p className="quiet">Don't add files with patient information.</p>
    </form>
  );
}
