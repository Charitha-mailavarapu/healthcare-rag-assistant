"""Gets text out of files and cuts it into passages."""

import io
import re
from dataclasses import dataclass

from pypdf import PdfReader
from pypdf.errors import PyPdfError

MAX_PAGE_CHARACTERS = 50_000
_BREAK = re.compile(r"(?<=[.!?])\s+|\n\s*\n")


class UnreadableFile(Exception):
    """The message is shown to the person who uploaded the file."""


@dataclass(frozen=True)
class Slice:
    start: int
    text: str


def media_type(content: bytes) -> str:
    """Decided from the bytes. The file name and the browser's claim can both be wrong."""
    if content.startswith(b"%PDF-"):
        return "application/pdf"
    try:
        content.decode("utf-8")
    except UnicodeDecodeError as error:
        raise UnreadableFile("Only PDF and plain text files can be read.") from error
    if b"\x00" in content:
        raise UnreadableFile("Only PDF and plain text files can be read.")
    return "text/plain"


def read_pages(content: bytes, max_pages: int) -> list[str]:
    if media_type(content) == "text/plain":
        # A form feed is the plain text sign for a new page.
        pages = content.decode("utf-8").replace("\r\n", "\n").split("\f")
    else:
        pages = _pdf_pages(content, max_pages)
    if len(pages) > max_pages:
        raise UnreadableFile(f"This file has more than {max_pages} pages. Split it and try again.")
    if any(len(page) > MAX_PAGE_CHARACTERS for page in pages):
        raise UnreadableFile("One page has too much text. Split the file and try again.")
    if not any(page.strip() for page in pages):
        raise UnreadableFile("No text was found. Scanned pages need text recognition first.")
    return clean(pages)


_SPLIT_WORD = re.compile(r"(\w+)-\n(\w+)")


def clean(pages: list[str]) -> list[str]:
    """Undoes what PDFs do to text: words split over two lines, odd spacing, and dotted lines."""
    known = {word.lower() for page in pages for word in re.findall(r"[^\W\d_]+", page)}

    def rejoin(match: re.Match[str]) -> str:
        left, right = match.groups()
        if (left + right).lower() in known:
            return left + right
        # "cost-" + "based" is a real hyphen. "labora-" + "tory" is not, as no such words exist.
        whole_words = left.lower() in known_alone and right.lower() in known_alone
        return f"{left}-{right}" if whole_words else left + right

    unsplit = [_SPLIT_WORD.sub(" ", page) for page in pages]
    known_alone = {w.lower() for page in unsplit for w in re.findall(r"[^\W\d_]+", page)}
    cleaned = []
    for page in pages:
        page = page.replace("\x00", "").replace("\u00ad", "")
        page = re.sub(r"\.{4,}", " ", page)
        page = re.sub(r"[^\S\n]+", " ", page)
        page = re.sub(r" ?\n ?", "\n", page)
        page = _SPLIT_WORD.sub(rejoin, page)
        cleaned.append(re.sub(r"\n{3,}", "\n\n", page).strip())
    return cleaned


def _pdf_pages(content: bytes, max_pages: int) -> list[str]:
    try:
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted:
            raise UnreadableFile("This PDF is locked. Remove the password and try again.")
        if len(reader.pages) > max_pages:
            raise UnreadableFile(
                f"This file has more than {max_pages} pages. Split it and try again."
            )
        return [page.extract_text() for page in reader.pages]
    except UnreadableFile:
        raise
    except (PyPdfError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as error:
        raise UnreadableFile("This PDF is damaged and can't be read.") from error


def cut(page: str, target: int) -> list[Slice]:
    """Packs whole sentences into passages. Neighbours share one sentence, so an answer that
    sits on the border is still complete in at least one of them."""
    sentences = _sentences(page, target)
    passages: list[Slice] = []
    first = 0
    while first < len(sentences):
        last = first
        while last + 1 < len(sentences) and sentences[last + 1][1] - sentences[first][0] <= target:
            last += 1
        start, end = sentences[first][0], sentences[last][1]
        passages.append(Slice(start, page[start:end]))
        if last + 1 == len(sentences):
            break
        first = last if last > first else last + 1
    return passages


def _sentences(page: str, longest: int) -> list[tuple[int, int]]:
    """Start and end of each sentence. Anything too long is split at a space."""
    pieces: list[tuple[int, int]] = []
    position = 0
    borders = [(m.start(), m.end()) for m in _BREAK.finditer(page)] + [(len(page), len(page))]
    for end, next_start in borders:
        while end - position > longest:
            space = page.rfind(" ", position + 1, position + longest)
            middle = space if space > position else position + longest
            pieces.append((position, middle))
            position = middle
        pieces.append((position, end))
        position = next_start
    trimmed = []
    for start, end in pieces:
        text = page[start:end]
        if text.strip():
            left = start + len(text) - len(text.lstrip())
            trimmed.append((left, left + len(text.strip())))
    return trimmed
