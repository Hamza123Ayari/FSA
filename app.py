"""
app.py
------
Streamlit web application for analysing financial statement PDFs and computing
six key financial ratios with GPT-4o (text + vision).

Run with:
    streamlit run app.py
"""

import json
import os
import tempfile

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from analyzer import calculate_ratios, extract_financial_data
from extractor import extract_pdf_content

load_dotenv()


# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="Financial Ratio Analyzer",
    page_icon="📊",
    layout="wide",
)

st.title("📊 Financial Statement Ratio Analyzer")
st.markdown(
    "Upload a PDF financial statement — text-based **or** scanned/image-based — "
    "to automatically extract key figures and compute the six standard ratios."
)


# ---------------------------------------------------------------------------
# Sidebar — configuration
# ---------------------------------------------------------------------------

with st.sidebar:
    st.header("⚙️ Configuration")

    api_key = st.text_input(
        "OpenAI API Key",
        type="password",
        value=os.getenv("OPENAI_API_KEY", ""),
        help="Requires GPT-4o (or GPT-4o-mini) access for vision support.",
    )

    model = st.selectbox(
        "Model",
        ["gpt-4o", "gpt-4o-mini", "gpt-4-turbo"],
        index=0,
        help=(
            "gpt-4o — best accuracy for scanned documents.\n"
            "gpt-4o-mini — faster and cheaper, slightly less accurate."
        ),
    )

    max_pages = st.slider(
        "Max pages to process",
        min_value=5,
        max_value=50,
        value=20,
        help=(
            "Large scanned PDFs can be expensive. "
            "Increase if financial tables appear late in the document."
        ),
    )

    st.markdown("---")
    st.markdown("**Supported input**")
    st.markdown("- Text-based PDFs\n- Scanned / image-only PDFs\n- French & English statements")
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

if not api_key:
    st.error("Please enter your OpenAI API key in the sidebar.")
    st.stop()


# ---------------------------------------------------------------------------
# Processing pipeline
# ---------------------------------------------------------------------------

st.markdown(f"**File:** `{uploaded_file.name}`")

# Save uploaded file to a temp path so PyMuPDF can open it
with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
    tmp.write(uploaded_file.read())
    tmp_path = tmp.name

try:
    # ── Step 1: Extract PDF content ────────────────────────────────────────
    with st.spinner("Step 1 / 3 — Extracting content from PDF…"):
        content = extract_pdf_content(tmp_path, max_pages=max_pages)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total pages in PDF",  content["total_pages"])
    c2.metric("Pages processed",     content["processed_pages"])
    c3.metric("Text pages",          content["text_pages"])
    c4.metric("Image pages (OCR)",   content["image_pages"])

    # ── Step 2: LLM extraction ─────────────────────────────────────────────
    with st.spinner("Step 2 / 3 — Analysing statement with AI (this may take ~20 s)…"):
        financial_data = extract_financial_data(content, api_key, model=model)

    # ── Step 3: Calculate ratios ───────────────────────────────────────────
    with st.spinner("Step 3 / 3 — Computing ratios…"):
        results = calculate_ratios(financial_data)

    st.success("✅ Analysis complete!")

    # -----------------------------------------------------------------------
    # Results — Ratios
    # -----------------------------------------------------------------------
    st.header("📈 Financial Ratios")

    ratios = results["ratios"]

    def _fmt_pct(val):
        return f"{val:+.2f} %" if val is not None else "N/A"

    def _fmt_x(val, decimals=4):
        return f"{val:.{decimals}f} ×" if val is not None else "N/A"

    row1 = st.columns(3)
    row2 = st.columns(3)

    row1[0].metric(
        "Revenue Growth (YoY)",
        _fmt_pct(ratios.get("revenue_growth")),
        help="(Revenue_t − Revenue_t−1) / |Revenue_t−1|",
    )
    row1[1].metric(
        "Gross Margin",
        _fmt_pct(ratios.get("gross_margin")),
        help="Gross Profit / Revenue",
    )
    row1[2].metric(
        "EBITDA Margin",
        _fmt_pct(ratios.get("ebitda_margin")),
        help="EBITDA / Revenue",
    )
    row2[0].metric(
        "Asset Turnover",
        _fmt_x(ratios.get("asset_turnover")),
        help="Revenue / Total Assets",
    )
    row2[1].metric(
        "Debt-to-Asset",
        _fmt_x(ratios.get("debt_to_asset")),
        help="Total Debt / Total Assets",
    )
    row2[2].metric(
        "Current Ratio",
        _fmt_x(ratios.get("current_ratio")),
        help="Current Assets / Current Liabilities",
    )

    # Warnings
    if results["warnings"]:
        with st.expander("⚠️ Warnings & notes", expanded=True):
            for w in results["warnings"]:
                st.warning(w)

    # -----------------------------------------------------------------------
    # Results — Extracted figures
    # -----------------------------------------------------------------------
    st.header("📋 Extracted Financial Figures")

    ed = results["extracted_data"]
    currency   = ed.get("currency")   or "N/A"
    fiscal_yr  = ed.get("fiscal_year") or "N/A"
    unit       = ed.get("unit")        or "units"

    st.markdown(
        f"**Currency:** {currency} &nbsp;|&nbsp; "
        f"**Fiscal Year:** {fiscal_yr} &nbsp;|&nbsp; "
        f"**Values in:** {unit}"
    )

    if ed.get("notes"):
        st.info(f"🤖 AI notes: {ed['notes']}")

    def _fmtv(v):
        if v is None:
            return "— not found —"
        try:
            return f"{float(v):,.2f}"
        except (TypeError, ValueError):
            return str(v)

    table_rows = [
        ("Revenue (current year)",        ed.get("revenue_current")),
        ("Revenue (previous year)",       ed.get("revenue_previous")),
        ("Gross Profit",                  ed.get("gross_profit")),
        ("EBITDA",                        ed.get("ebitda")),
        ("Operating Income (EBIT)",       ed.get("operating_income")),
        ("Depreciation & Amortization",   ed.get("depreciation_amortization")),
        ("Total Assets",                  ed.get("total_assets")),
        ("Current Assets",                ed.get("current_assets")),
        ("Current Liabilities",           ed.get("current_liabilities")),
        ("Total Debt",                    ed.get("total_debt")),
    ]

    df_raw = pd.DataFrame(table_rows, columns=["Line Item", f"Value ({currency})"])
    df_raw[f"Value ({currency})"] = df_raw[f"Value ({currency})"].apply(_fmtv)
    st.dataframe(df_raw, use_container_width=True, hide_index=True)

    # -----------------------------------------------------------------------
    # Export
    # -----------------------------------------------------------------------
    st.header("💾 Export Results")

    export_payload = {
        "file": uploaded_file.name,
        "fiscal_year": fiscal_yr,
        "currency": currency,
        "unit": unit,
        "ratios": {
            k: round(v, 6) if v is not None else None
            for k, v in ratios.items()
        },
        "extracted_figures": {
            k: ed.get(k)
            for k in (
                "revenue_current", "revenue_previous", "gross_profit",
                "ebitda", "operating_income", "depreciation_amortization",
                "total_assets", "current_assets", "current_liabilities", "total_debt",
            )
        },
        "warnings": results["warnings"],
    }

    col_dl1, col_dl2 = st.columns(2)

    with col_dl1:
        st.download_button(
            "⬇️ Download JSON",
            data=json.dumps(export_payload, indent=2, ensure_ascii=False),
            file_name="financial_ratios.json",
            mime="application/json",
        )

    with col_dl2:
        flat = {**export_payload["ratios"], **export_payload["extracted_figures"]}
        flat["currency"] = currency
        flat["fiscal_year"] = fiscal_yr
        flat["unit"] = unit
        flat_df = pd.DataFrame([flat])
        st.download_button(
            "⬇️ Download CSV",
            data=flat_df.to_csv(index=False),
            file_name="financial_ratios.csv",
            mime="text/csv",
        )

except Exception as exc:
    st.error(f"❌ An error occurred: {exc}")
    with st.expander("Full traceback"):
        st.exception(exc)

finally:
    # Always clean up the temporary file
    try:
        os.unlink(tmp_path)
    except OSError:
        pass
