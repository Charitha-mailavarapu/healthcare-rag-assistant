export interface Piece {
  text: string;
  marked: boolean;
}

/**
 * Splits page text around the quote. The server counts whole characters, but JavaScript counts
 * some (like emoji) as two, so this counts the server's way.
 */
export function pieces(page: string, start: number, end: number): Piece[] {
  const characters = Array.from(page);
  const part = (from: number, to: number, marked: boolean) => ({
    text: characters.slice(from, to).join(""),
    marked,
  });
  return [
    part(0, start, false),
    part(start, end, true),
    part(end, characters.length, false),
  ].filter((piece) => piece.text !== "");
}

/**
 * Joins lines that a PDF broke only because the paper ended. Short lines are kept, since they are
 * usually headings. Each break becomes one space, so the quote's position stays right.
 */
export function joinLines(page: string): string {
  return page.replace(/([^\n]+)\n(?=\S)/g, (whole, line: string) =>
    line.length > 60 && !/[.!?:]$/.test(line.trimEnd()) ? `${line} ` : whole,
  );
}
