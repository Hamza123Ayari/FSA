"""
app_free.py
-----------
Streamlit web application for analysing financial statement PDFs at zero cost:
  • Tesseract OCR  — converts scanned pages to text locally (no API cost)
  • Google Gemini  — free-tier API for financial data extraction from text

Run with:
    streamlit run app_free.py
"""

import json
import os
import tempfile

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from analyzer_free import calculate_ratios, extract_financial_data_free
from extractor_free import DEFAULT_TESSERACT_PATH, check_tesseract, extract_pdf_content_free

load_dotenv()


# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="Financial Ratio Analyzer (Free)",
    page_icon="📊",
    layout="wide",
)

st.title("📊 Financial Statement Ratio Analyzer")
st.caption("Free edition — powered by Tesseract OCR + Google Gemini")
st.markdown(
    "Upload a PDF financial statement — text-based **or** scanned/image-based — "
    "to automatically extract key figures and compute six standard ratios. "
    "Completely free: OCR runs locally, Gemini API has a generous free tier."
)


# ---------------------------------------------------------------------------
# Sidebar — configuration
# ---------------------------------------------------------------------------

with st.sidebar:
    st.header("⚙️ Configuration")

    # ── Gemini ─────────────────────────────────────────────────────────────
    st.subheader("Google Gemini")
    gemini_key = st.text_input(
        "Gemini API Key",
        type="password",
        value=os.getenv("GEMINI_API_KEY", ""),
        help=(
            "Get a free key at https://aistudio.google.com/app/apikey\n"
            "Free tier: 15 req/min, 1 million tokens/day (Gemini 2.0 Flash)."
        ),
    )

    gemini_model = st.selectbox(
        "Model",
        [
            "gemini-2.5-flash",
            "gemini-3-flash-preview",
            "gemini-2.5-flash-lite",
            "gemini-3.1-flash-lite-preview",
            "gemini-2.0-flash",
            "gemini-1.5-flash",
        ],
        index=0,
        help=(
            "gemini-2.5-flash           — latest stable, free tier, recommended.\n"
            "gemini-3-flash-preview     — newest preview, free tier.\n"
            "gemini-2.5-flash-lite      — lighter 2.5, faster & cheaper.\n"
            "gemini-3.1-flash-lite-preview — lightest 3.x, free tier.\n"
            "gemini-2.0-flash           — previous generation, free tier.\n"
            "gemini-1.5-flash           — older fallback, free tier."
        ),
    )

    # ── Tesseract ──────────────────────────────────────────────────────────
    st.subheader("Tesseract OCR")
    tesseract_path = st.text_input(
        "Path to tesseract.exe",
        value=DEFAULT_TESSERACT_PATH,
        help=(
            "Windows default: C:\\Program Files\\Tesseract-OCR\\tesseract.exe\n"
            "Download: https://github.com/UB-Mannheim/tesseract/wiki"
        ),
    )

    ocr_lang = st.text_input(
        "OCR language(s)",
        value="fra+eng",
        help=(
            "Tesseract language codes separated by +.\n"
            "fra=French, eng=English, ara=Arabic.\n"
            "Install language packs with the Tesseract installer."
        ),
    )

    # Tesseract health-check
    tess_ok, tess_msg = check_tesseract(tesseract_path or None)
    if tess_ok:
        st.success(f"✅ {tess_msg}")
    else:
        st.error(f"❌ {tess_msg}")

    # ── PDF options ────────────────────────────────────────────────────────
    st.subheader("PDF options")
    max_pages = st.slider(
        "Max pages to process",
        min_value=5,
        max_value=50,
        value=20,
        help="Increase if financial tables appear late in the document.",
    )

    st.markdown("---")
    st.markdown("**Ratios computed**")
    for r in [
        "Revenue Growth (YoY)",
        "Gross Margin",
        "EBITDA Margin",
        "Asset Turnover",
        "Debt-to-Asset",
        "Current Ratio",
    ]:
        st.markdown(f"- {r}")

    st.markdown("---")
    st.markdown("**Cost**")
    st.markdown("OCR: **free** (local)\nGemini: **free** (quota-based)")


# ---------------------------------------------------------------------------
# File upload
# ---------------------------------------------------------------------------

uploaded_file = st.file_uploader(
    "Upload Financial Statement (PDF)",
    type=["pdf"],
)

if not uploaded_file:
    st.info("👆 Upload a PDF to get started.")
    st.stop()

if not gemini_key:
    st.error("Please enter your Gemini API key in the sidebar.")
    st.stop()

if not tess_ok:
    st.error(
        "Tesseract OCR is not accessible. "
        "Install it and set the correct path in the sidebar."
    )
    st.stop()


# ---------------------------------------------------------------------------
# Processing pipeline
# ---------------------------------------------------------------------------

st.markdown(f"**File:** `{uploaded_file.name}`")

with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
    tmp.write(uploaded_file.read())
    tmp_path = tmp.name

try:
    # ── Step 1: Extract PDF content ────────────────────────────────────────
    with st.spinner("Step 1 / 3 — Extracting content (native text + Tesseract OCR)…"):
        content = extract_pdf_content_free(
            tmp_path,
            tesseract_cmd=tesseract_path or None,
            ocr_lang=ocr_lang,
            max_pages=max_pages,
        )

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total pages",        content["total_pages"])
    c2.metric("Pages processed",    content["processed_pages"])
    c3.metric("Native text pages",  content["native_text_pages"])
    c4.metric("OCR pages",          content["ocr_pages"])

    if not content["combined_text"].strip():
        st.error(
            "No text could be extracted from this PDF. "
            "Ensure Tesseract is installed with the correct language packs."
        )
        st.stop()

    # Optional: show raw extracted text for debugging
    with st.expander("🔍 View extracted text (for debugging)", expanded=False):
        st.text_area(
            "Combined text sent to Gemini",
            value=content["combined_text"][:4000]
            + (" … [truncated for display]" if len(content["combined_text"]) > 4000 else ""),
            height=300,
            disabled=True,
        )

    # ── Step 2: Gemini extraction ──────────────────────────────────────────
    with st.spinner("Step 2 / 3 — Analysing statement with Gemini…"):
        financial_data = extract_financial_data_free(
            content["combined_text"],
            api_key=gemini_key,
            model=gemini_model,
        )

    # ── Step 2b: Let the user review & adjust extracted figures ───────────
    st.header("✏️ Review & Adjust Extracted Figures")

    ed0 = financial_data
    currency  = ed0.get("currency")    or "N/A"
    fiscal_yr = ed0.get("fiscal_year") or "N/A"
    unit      = ed0.get("unit")        or "units"

    st.markdown(
        f"**Currency:** {currency} &nbsp;|&nbsp; "
        f"**Fiscal Year:** {fiscal_yr} &nbsp;|&nbsp; "
        f"**Values in:** {unit}"
    )
    if ed0.get("notes"):
        st.info(f"🤖 Gemini notes: {ed0['notes']}")

    def _num(key):
        """Return a float or None from extracted data."""
        v = ed0.get(key)
        try:
            return float(v) if v is not None else None
        except (TypeError, ValueError):
            return None

    def _input(label, key, col):
        raw = _num(key)
        return col.number_input(
            label,
            value=raw if raw is not None else 0.0,
            format="%.2f",
            step=1.0,
            key=f"adj_{key}",
        )

    st.markdown("*Edit any value below before calculating. Set to **0** to mark as unavailable.*")

    r1, r2 = st.columns(2)
    r3, r4 = st.columns(2)
    r5, r6 = st.columns(2)
    r7, r8 = st.columns(2)
    r9, r10 = st.columns(2)

    adj_revenue_current          = _input("Revenue (current year)",        "revenue_current",          r1)
    adj_revenue_previous         = _input("Revenue (previous year)",        "revenue_previous",         r2)
    adj_achat_consomme           = _input("Achats consommés",               "achat_consomme",           r3)
    adj_operating_income         = _input("Operating Income (EBIT)",        "operating_income",         r4)
    adj_dna                      = _input("Depreciation & Amortization",    "depreciation_amortization",r5)
    adj_total_assets             = _input("Total Assets (current year)",    "total_assets",             r6)
    adj_total_assets_previous    = _input("Total Assets (previous year)",   "total_assets_previous",    r7)
    adj_current_assets           = _input("Current Assets",                 "current_assets",           r8)
    adj_current_liabilities      = _input("Current Liabilities",            "current_liabilities",      r9)
    adj_total_debt               = _input("Total Debt",                     "total_debt",               r10)

    def _z(v):
        """Return None when the user left the field at 0 (means 'not available')."""
        return v if v != 0.0 else None

    adjusted_data = {
        **financial_data,
        "revenue_current":          _z(adj_revenue_current),
        "revenue_previous":         _z(adj_revenue_previous),
        "achat_consomme":           _z(adj_achat_consomme),
        "operating_income":         _z(adj_operating_income),
        "depreciation_amortization":_z(adj_dna),
        "total_assets":             _z(adj_total_assets),
        "total_assets_previous":    _z(adj_total_assets_previous),
        "current_assets":           _z(adj_current_assets),
        "current_liabilities":      _z(adj_current_liabilities),
        "total_debt":               _z(adj_total_debt),
    }

    # ── Step 3: Calculate ratios ───────────────────────────────────────────
    with st.spinner("Step 3 / 3 — Computing ratios…"):
        results = calculate_ratios(adjusted_data)

    st.success("✅ Analysis complete!")

    # -----------------------------------------------------------------------
    # Results — Ratios
    # -----------------------------------------------------------------------
    st.header("📈 Financial Ratios")

    ratios = results["ratios"]

    def _fmt_pct(val):
        return f"{val:+.2f} %" if val is not None else "N/A"

    def _fmt_x(val, d=4):
        return f"{val:.{d}f} ×" if val is not None else "N/A"
    row1 = st.columns(3)
    row2 = st.columns(3)

    row1[0].metric("Revenue Growth (ln×100)",   _fmt_pct(ratios["revenue_growth"] * 100 if ratios.get("revenue_growth") is not None else None),
                   help="ln(Revenue_t / Revenue_t−1) × 100")
    row1[1].metric("Gross Margin",          _fmt_pct(ratios.get("gross_margin")),
                   help="Gross Profit / Revenue")
    row1[2].metric("EBITDA Margin",         _fmt_pct(ratios.get("ebitda_margin")),
                   help="EBITDA / Revenue")
    row2[0].metric("Asset Turnover",        _fmt_x(ratios.get("asset_turnover")),
                   help="Revenue / Total Assets")
    row2[1].metric("Debt-to-Asset",         _fmt_pct(ratios["debt_to_asset"] * 100 if ratios.get("debt_to_asset") is not None else None),
                   help="Total Debt / Total Assets")
    row2[2].metric("Current Ratio",         _fmt_x(ratios.get("current_ratio")),
                   help="Current Assets / Current Liabilities")

    if results["warnings"]:
        with st.expander("⚠️ Warnings & notes", expanded=True):
            for w in results["warnings"]:
                st.warning(w)

    # -----------------------------------------------------------------------
    # Export
    # -----------------------------------------------------------------------
    st.header("💾 Export Results")

    ed = adjusted_data

    export_payload = {
        "file":       uploaded_file.name,
        "model":      gemini_model,
        "fiscal_year": fiscal_yr,
        "currency":   currency,
        "unit":       unit,
        "ratios": {
            k: round(v, 6) if v is not None else None
            for k, v in ratios.items()
        },
        "extracted_figures": {
            k: ed.get(k)
            for k in (
                "revenue_current", "revenue_previous", "achat_consomme",
                "operating_income", "depreciation_amortization",
                "total_assets", "total_assets_previous",
                "current_assets", "current_liabilities", "total_debt",
            )
        },
        "warnings": results["warnings"],
    }

    col1, col2 = st.columns(2)
    with col1:
        st.download_button(
            "⬇️ Download JSON",
            data=json.dumps(export_payload, indent=2, ensure_ascii=False),
            file_name="financial_ratios.json",
            mime="application/json",
        )
    with col2:
        flat = {**export_payload["ratios"], **export_payload["extracted_figures"]}
        flat.update({"currency": currency, "fiscal_year": fiscal_yr, "unit": unit})
        st.download_button(
            "⬇️ Download CSV",
            data=pd.DataFrame([flat]).to_csv(index=False),
            file_name="financial_ratios.csv",
            mime="text/csv",
        )

except Exception as exc:
    st.error(f"❌ An error occurred: {exc}")
    with st.expander("Full traceback"):
        st.exception(exc)

finally:
    try:
        os.unlink(tmp_path)
    except OSError:
        pass
