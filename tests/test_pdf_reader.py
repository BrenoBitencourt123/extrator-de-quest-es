import fitz

from src.pdf_reader import read_pdf_pages


def _build_pdf_with_texts(texts: list[str]) -> bytes:
    doc = fitz.open()
    for text in texts:
        page = doc.new_page()
        if text:
            page.insert_text((72, 72), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def test_read_pdf_pages_returns_page_list() -> None:
    pdf_bytes = _build_pdf_with_texts(["Pagina 1", "Pagina 2"])
    pages = read_pdf_pages(pdf_bytes)

    assert len(pages) == 2
    assert pages[0].page_number == 1
    assert "Pagina 1" in pages[0].text
    assert pages[1].page_number == 2


def test_read_pdf_pages_handles_empty_page() -> None:
    pdf_bytes = _build_pdf_with_texts(["", "Com texto"])
    pages = read_pdf_pages(pdf_bytes)

    assert len(pages) == 2
    assert pages[0].char_count == 0
    assert pages[1].char_count > 0

