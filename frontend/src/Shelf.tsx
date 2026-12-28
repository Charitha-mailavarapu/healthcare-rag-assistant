import { useEffect, useState } from "react";
import { getLibrary, type LibraryItem, openOriginal } from "./api";

/** What there is to ask about. Fills the page's place until the first answer. */
export function Shelf({ onError }: { onError: (problem: unknown) => void }) {
  const [items, setItems] = useState<LibraryItem[]>([]);
  useEffect(() => {
    getLibrary()
      .then((all) => setItems(all.filter((item) => item.status === "ready")))
      .catch(onError);
  }, [onError]);
  if (items.length === 0) return null;
  const pages = items.reduce((sum, item) => sum + item.page_count, 0);

  return (
    <section className="shelf">
      <h2>
        {items.length} documents, {pages} pages
      </h2>
      <ul>
        {items.map((item) => (
          <li key={item.id}>
            <button onClick={() => openOriginal(item.id, 1).catch(onError)}>
              <span>{item.title}</span>
              <span className="quiet">
                {item.audience === "managers" ? "Managers only" : (item.published ?? "")}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
