import io

import pytest
from pypdf import PdfWriter

from app.reading import UnreadableFile, clean, cut, read_pages


def blank_pdf(pages=1, password=None):
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(200, 200)
    if password:
        writer.encrypt(password)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def test_passages_are_exact_slices_that_cover_every_sentence():
    sentences = [f"Rule {n} says that step {n} comes after step {n - 1}." for n in range(1, 60)]
    page = " ".join(sentences)
    passages = cut(page, 300)
    assert len(passages) > 5
    for passage in passages:
        assert page[passage.start : passage.start + len(passage.text)] == passage.text
        assert len(passage.text) <= 300
    for sentence in sentences:
        assert any(sentence in passage.text for passage in passages)


def test_neighbours_share_a_sentence():
    page = "First one here. Second one here. Third one here. Fourth one here."
    first, second = cut(page, 35)[:2]
    assert first.text.endswith("Second one here.")
    assert second.text.startswith("Second one here.")


@pytest.mark.parametrize("page", ["", "   \n\n ", "x" * 5000, "word " * 2000, "a. " * 900])
def test_odd_pages_never_hang_or_lose_text(page):
    passages = cut(page, 100)
    joined = "".join(p.text for p in passages)
    assert bool(passages) == bool(page.strip())
    assert len(joined.replace(" ", "")) >= len(page.replace(" ", "").strip())


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (blank_pdf(), "No text was found"),
        (blank_pdf(password="x"), "locked"),
        (blank_pdf(pages=4), "more than 3 pages"),
        (b"%PDF-1.7 broken", "damaged"),
        (b"\x89PNG\r\n\x1a\n\x00\xff", "Only PDF"),
        (b"hello\x00there", "Only PDF"),
        (b"  \n ", "No text was found"),
    ],
)
def test_bad_files_get_a_clear_message(content, message):
    with pytest.raises(UnreadableFile, match=message):
        read_pages(content, max_pages=3)


def test_words_split_over_two_lines_are_joined():
    page = "An accredited labora-\ntory charges a cost-\nbased fee. Call the labora-\ntory."
    other = "The cost is based on time."
    assert clean([page, other])[0] == (
        "An accredited laboratory charges a cost-based fee. Call the laboratory."
    )


def test_odd_spacing_and_dotted_lines_are_tidied():
    assert clean(["Cold   chain ........ 3\n \n \n \nNext\x00"]) == ["Cold chain 3\n\nNext"]


def test_plain_text_pages():
    assert read_pages(b"Page one\x0cPage two", max_pages=3) == ["Page one", "Page two"]
