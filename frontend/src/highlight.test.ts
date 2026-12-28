import { expect, test } from "vitest";
import { joinLines, pieces } from "./highlight";

test("marks only the quote", () => {
  expect(pieces("Call within 2 days. Then stop.", 5, 18)).toEqual([
    { text: "Call ", marked: false },
    { text: "within 2 days", marked: true },
    { text: ". Then stop.", marked: false },
  ]);
});

test("a quote at the edge leaves no empty pieces", () => {
  expect(pieces("Stop now", 0, 8)).toEqual([{ text: "Stop now", marked: true }]);
});

test("emoji before the quote don't shift it", () => {
  const page = "😀😀 Keep cold";
  expect(pieces(page, 3, 12).find((piece) => piece.marked)?.text).toBe("Keep cold");
});

test("joining lines keeps headings and never changes the length", () => {
  const long = "Refill requests come by phone, the patient portal or the pharmacy and";
  const page = `Taking a request\n${long}\nmore.\nNext rule.`;
  const joined = joinLines(page);
  expect(joined).toBe(`Taking a request\n${long} more.\nNext rule.`);
  expect(joined).toHaveLength(page.length);
});
