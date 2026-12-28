import { useEffect, useRef, useState } from "react";
import { type Claim, getPage, messageOf, openOriginal, type PageText } from "./api";
import { joinLines, pieces } from "./highlight";

/** The cited page, with the quote highlighted. */
export function Sheet({ claim }: { claim: Claim }) {
  const [page, setPage] = useState<PageText | null>(null);
  const [error, setError] = useState("");
  const mark = useRef<HTMLElement>(null);

  useEffect(() => {
    let current = true;
    getPage(claim.document_id, claim.page)
      .then((result) => current && setPage(result))
      .catch((problem) => current && setError(messageOf(problem)));
    return () => {
      current = false;
    };
  }, [claim.document_id, claim.page]);

  useEffect(() => {
    // Moves only the paper, so the rest of the screen stays where it is.
    const paper = mark.current?.parentElement;
    if (mark.current && paper) {
      paper.scrollTop = mark.current.offsetTop - paper.offsetTop - paper.clientHeight / 3;
    }
  }, [page, claim]);

  return (
    <aside className="sheet" aria-label="Source page">
      <header>
        <h2>{claim.title}</h2>
        <button className="plain" onClick={() => openOriginal(claim.document_id, claim.page).catch((p) => setError(messageOf(p)))}>
          Open the original file
        </button>
      </header>
      {error && <p className="problem">{error}</p>}
      {page && (
        <>
          <div className="paper" tabIndex={0}>
            {pieces(joinLines(page.text), claim.start, claim.end).map((piece, i) =>
              piece.marked ? (
                <mark key={i} ref={mark}>
                  {piece.text}
                </mark>
              ) : (
                <span key={i}>{piece.text}</span>
              ),
            )}
          </div>
          <footer>
            Page {page.number} of {page.page_count}
          </footer>
        </>
      )}
    </aside>
  );
}
