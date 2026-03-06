"""
extractor_free.py
-----------------
Extracts content from financial statement PDFs using:
  - PyMuPDF native text extraction for text-based pages.
  - Tesseract OCR (via pytesseract) for scanned / image-only pages.

The result is always plain text — no base64 images — making it compatible
with any text-only LLM (e.g. Gemini free tier).
"""

import io

import fitz  # PyMuPDF
import pytesseract
from PIL import Image


# Default Tesseract executable path on Windows
DEFAULT_TESSERACT_PATH = r"C:\Program Files\Tesseract-OCR\tesseract.exe"


def _configure_tesseract(tesseract_cmd: str | None) -> None:
    """Set the Tesseract binary path if provided."""
    if tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd


def _ocr_page(pix: fitz.Pixmap, lang: str) -> str:
    """
    Run Tesseract OCR on a PyMuPDF Pixmap.
    Falls back to English if the requested language pack is unavailable.
    """
    img = Image.open(io.BytesIO(pix.tobytes("png")))

    # --psm 3 : fully automatic page segmentation (best for mixed layouts & tables)
    # --oem 3 : use both Legacy + LSTM (most accurate)
    config = "--psm 3 --oem 3"

    try:
        text = pytesseract.image_to_string(img, lang=lang, config=config)
    except pytesseract.pytesseract.TesseractError:
        # Language pack not installed — fall back to English
        text = pytesseract.image_to_string(img, lang="eng", config=config)

    return text.strip()


def extract_pdf_content_free(
    pdf_path: str,
    tesseract_cmd: str | None = None,
    ocr_lang: str = "fra+eng",
    max_pages: int = 30,
) -> dict:
    """
    Open a PDF and return structured text content for every page.

    Each page entry has:
        page    : 1-based page number
        method  : "native" | "ocr"
        content : extracted / OCR'd text

    Also returns a "combined_text" key with all pages concatenated, ready to
    send directly to an LLM.

    Parameters
    ----------
    pdf_path       : path to the PDF file
    tesseract_cmd  : full path to the Tesseract executable (optional on Unix)
    ocr_lang       : Tesseract language string, e.g. "fra+eng" or "ara+fra+eng"
    max_pages      : process at most this many pages (cost / speed guard)
    """
    _configure_tesseract(tesseract_cmd)

    doc = fitz.open(pdf_path)
    total_pages = len(doc)
    pages_to_process = min(total_pages, max_pages)

    pages_content = []

    for page_num in range(pages_to_process):
        page = doc[page_num]
        native_text = page.get_text().strip()

        if len(native_text) >= 50:
            pages_content.append({
                "page":    page_num + 1,
                "method":  "native",
                "content": native_text,
            })
        else:
            # Render at 2× scale for better OCR accuracy
            mat = fitz.Matrix(2.0, 2.0)
            pix = page.get_pixmap(matrix=mat)
            ocr_text = _ocr_page(pix, ocr_lang)
            pages_content.append({
                "page":    page_num + 1,
                "method":  "ocr",
                "content": ocr_text,
            })

    doc.close()

    native_count = sum(1 for p in pages_content if p["method"] == "native")
    ocr_count    = sum(1 for p in pages_content if p["method"] == "ocr")

    combined = "\n\n".join(
        f"=== Page {p['page']} ===\n{p['content']}"
        for p in pages_content
        if p["content"]
    )

    return {
        "pages":             pages_content,
        "total_pages":       total_pages,
        "processed_pages":   pages_to_process,
        "native_text_pages": native_count,
        "ocr_pages":         ocr_count,
        "combined_text":     combined,
    }


def check_tesseract(tesseract_cmd: str | None = None) -> tuple[bool, str]:
    """
    Check whether Tesseract is installed and accessible.

    Returns (ok: bool, message: str).
    """
    _configure_tesseract(tesseract_cmd)
    try:
        version = pytesseract.get_tesseract_version()
        return True, f"Tesseract {version} found."
    except pytesseract.pytesseract.TesseractNotFoundError:
        return False, (
            "Tesseract not found. "
            "Download and install it from https://github.com/UB-Mannheim/tesseract/wiki "
            "then enter the path to tesseract.exe in the sidebar."
        )
    except Exception as exc:
        return False, f"Tesseract error: {exc}"
