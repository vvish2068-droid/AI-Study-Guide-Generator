"""Step 2 - Read text out of an uploaded lecture PDF (max 15 pages)."""
import re
from pypdf import PdfReader

MAX_PAGES = 15
MAX_CHARS = 60_000          # keeps the prompt comfortably inside the context window
MIN_CHARS = 200             # below this the PDF is probably scanned images


class PDFError(Exception):
    """A problem with the uploaded PDF that we can explain to the student."""


def _clean(text: str) -> str:
    text = text.replace("\x00", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_pdf_text(file) -> tuple[str, int, bool]:
    """Return (text, page_count, was_truncated). Raises PDFError on bad input."""
    try:
        reader = PdfReader(file)
        if reader.is_encrypted and not reader.decrypt(""):
            raise PDFError("This PDF is password-protected. Please upload an unlocked copy.")
        n_pages = len(reader.pages)
    except PDFError:
        raise
    except Exception as exc:
        raise PDFError(f"Could not open this PDF ({exc}).") from exc

    if n_pages > MAX_PAGES:
        raise PDFError(
            f"This PDF has {n_pages} pages. The limit is {MAX_PAGES} - "
            "split it into smaller parts and generate a pack for each."
        )

    chunks = []
    for i, page in enumerate(reader.pages, start=1):
        page_text = _clean(page.extract_text() or "")
        if page_text:
            chunks.append(f"[Page {i}]\n{page_text}")
    text = "\n\n".join(chunks)

    if len(text) < MIN_CHARS:
        raise PDFError(
            "Very little text could be extracted - this looks like a scanned PDF "
            "(images only). Run OCR on it first, or paste the text instead."
        )

    truncated = len(text) > MAX_CHARS
    return text[:MAX_CHARS], n_pages, truncated


def prepare_pasted_text(text: str) -> tuple[str, bool]:
    text = _clean(text)
    if len(text) < MIN_CHARS:
        raise PDFError("Please paste at least a few paragraphs of content.")
    return text[:MAX_CHARS], len(text) > MAX_CHARS