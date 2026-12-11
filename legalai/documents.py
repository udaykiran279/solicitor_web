"""Extract selectable text from short PDF and TXT files; no OCR."""
from .classifier import MAX_CHARS

MAX_BYTES = 5 * 1024 * 1024
MAX_PAGES = 20

def extract_text(name: str, data: bytes) -> str:
    if len(data) > MAX_BYTES:
        raise ValueError("File exceeds 5 MB.")
    if name.lower().endswith('.txt'):
        try:
            text = data.decode('utf-8-sig')
        except UnicodeDecodeError as exc:
            raise ValueError("Use a UTF-8 text file.") from exc
    elif name.lower().endswith('.pdf'):
        import pymupdf
        try:
            with pymupdf.open(stream=data, filetype='pdf') as doc:
                if doc.needs_pass:
                    raise ValueError("Password-protected PDFs are not supported.")
                if len(doc) > MAX_PAGES:
                    raise ValueError(f"PDF exceeds {MAX_PAGES} pages.")
                text = '\n\n'.join(page.get_text() for page in doc)
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError("Could not read this PDF.") from exc
    else:
        raise ValueError("Only PDF and TXT files are supported.")
    text = text.strip()
    if not text:
        raise ValueError("No selectable text found. Scanned PDFs are not supported.")
    if len(text) > MAX_CHARS:
        raise ValueError(f"Extracted text exceeds {MAX_CHARS:,} characters. Use a shorter excerpt.")
    return text
