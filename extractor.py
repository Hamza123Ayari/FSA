"""
extractor.py
------------
Extracts content from financial statement PDFs.
- Text-based pages: text is extracted directly with PyMuPDF.
- Image-based pages (scanned): rendered to PNG images for GPT-4o Vision OCR.
"""

import base64
import fitz  # PyMuPDF


def extract_pdf_content(pdf_path: str, max_pages: int = 30) -> dict:
    """
    Open a PDF and return a structured dict of page contents.

    Each page entry has:
        type    : "text" | "image"
        content : raw text (for text pages) or base64-encoded PNG (for image pages)
        page    : 1-based page number

    A page is treated as image-based when it has fewer than 50 extractable characters
    (handles scanned documents where embedded images carry all the content).
    """
    doc = fitz.open(pdf_path)
    total_pages = len(doc)
    pages_to_process = min(total_pages, max_pages)

    pages_content = []

    for page_num in range(pages_to_process):
        page = doc[page_num]
        text = page.get_text().strip()

        if len(text) >= 50:
            # Sufficient text: pass it directly to the LLM
            pages_content.append({
                "type": "text",
                "content": text,
                "page": page_num + 1,
            })
        else:
            # Image-based page: render at 2× scale (~144 DPI on a 72-DPI base)
            # 2× gives good legibility for financial tables while keeping token count manageable
            mat = fitz.Matrix(2.0, 2.0)
            pix = page.get_pixmap(matrix=mat)
            img_bytes = pix.tobytes("png")
            img_b64 = base64.b64encode(img_bytes).decode()
            pages_content.append({
                "type": "image",
                "content": img_b64,
                "page": page_num + 1,
            })

    doc.close()

    text_count = sum(1 for p in pages_content if p["type"] == "text")
    image_count = sum(1 for p in pages_content if p["type"] == "image")

    return {
        "pages": pages_content,
        "total_pages": total_pages,
        "processed_pages": pages_to_process,
        "text_pages": text_count,
        "image_pages": image_count,
    }
