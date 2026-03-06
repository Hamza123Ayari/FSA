"""
analyzer_free.py
----------------
Two responsibilities:
  1. extract_financial_data_free() — calls Google Gemini to parse the OCR'd /
     native text from a financial statement and return raw figures as JSON.
  2. calculate_ratios()            — derives the six target ratios from those
     figures (identical logic to analyzer.py; no LLM involved here).
"""

import json
import math
import re

from google import genai
from google.genai import types
from json_repair import repair_json


# ---------------------------------------------------------------------------
# System prompt (same financial-knowledge as the GPT version)
# ---------------------------------------------------------------------------

_SYSTEM_PROMPT = """You are a senior financial analyst with expertise in reading \
financial statements written in French, English, Arabic, or any other language.

The text you receive may have been produced by OCR (Tesseract) on scanned pages, \
so it may contain minor character-recognition errors (e.g. "0" vs "O", missing \
spaces, garbled numbers). Use context and your financial knowledge to correct \
obvious OCR artefacts when extracting figures.

Common French / Moroccan (CGNC) accounting terminology you may encounter:
  • Chiffre d'affaires / Produits d'exploitation          → Revenue
  • Achats consommés / Coût des marchandises vendues       → Consumed Purchases (achat_consomme)
  • Résultat d'exploitation                               → Operating Income (EBIT)
  • Dotations aux amortissements et provisions            → Depreciation & Amortization
  • EBITDA / EBE (Excédent Brut d'Exploitation)          → not extracted; computed as Operating Income + D&A
  • Total actif / Total de l'actif                        → Total Assets
  • Actif circulant / Actif courant                       → Current Assets
  • Passif circulant / Dettes à court terme               → Current Liabilities
  • Dettes de financement / Emprunts et dettes financières → Long-term Financial Debt
  • Trésorerie passif / Concours bancaires                → Short-term Bank Debt
  • Total dettes financières (court + long terme)         → Total Debt

Return ONLY a JSON object with these exact keys (use null for any value not found):
{
  "revenue_current":             <number|null>,
  "revenue_previous":            <number|null>,
  "achat_consomme":              <number|null>,   // Achats consommés / cost of consumed purchases
  "operating_income":            <number|null>,
  "depreciation_amortization":   <number|null>,
  "total_assets":                <number|null>,   // Total Assets — most recent year
  "total_assets_previous":       <number|null>,   // Total Assets — prior year (for average asset turnover)
  "current_assets":              <number|null>,
  "current_liabilities":         <number|null>,
  "total_debt":                  <number|null>,
  "currency":                    "<string>",
  "fiscal_year":                 "<string>",
  "unit":                        "<string>",
  "notes":                       "<string>"
}

Rules:
  • Return pure numbers — no currency symbols, thousand-separators, or spaces.
    Example: 1 234 567,89 MAD → 1234567.89
    Decimal comma (French) → convert to decimal point: 1.234,56 → 1234.56
  • When a statement shows two columns (current year / prior year), use the
    MOST RECENT period for all "current" fields.
  • Do NOT confuse subtotals with grand totals.
  • If "total_debt" is not directly stated, sum all financial borrowings
    (long-term loans + short-term bank credit lines).
  • Be robust to OCR noise: "l" may be "1", "O" may be "0", spaces may be
    missing inside numbers, etc.
"""


# ---------------------------------------------------------------------------
# LLM extraction
# ---------------------------------------------------------------------------

def extract_financial_data_free(
    combined_text: str,
    api_key: str,
    model: str = "gemini-2.5-flash",
) -> dict:
    """
    Send the full OCR'd / native text to Gemini and receive structured JSON
    with the required financial figures.

    Parameters
    ----------
    combined_text : all page text concatenated (output of extractor_free)
    api_key       : Google Gemini API key
    model         : Gemini model name (gemini-2.5-flash is free-tier friendly)
    """
    client = genai.Client(api_key=api_key)

    prompt = (
        _SYSTEM_PROMPT
        + "\n\n--- FINANCIAL STATEMENT TEXT ---\n"
        + combined_text
        + "\n\n--- END OF STATEMENT ---\n\n"
        "Extract all required financial figures as instructed and return the JSON object."
    )

    response = client.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0,        # deterministic
            max_output_tokens=8192,
            # Disable thinking — Gemini 2.5 Flash uses thinking tokens by default
            # which eat into the output budget and can truncate the JSON response.
            thinking_config=types.ThinkingConfig(thinking_budget=0),
        ),
    )

    raw = response.text.strip()

    # 1. Strip markdown code fences (``` or ```json ... ```)
    raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.IGNORECASE)
    raw = re.sub(r"\s*```\s*$", "", raw)
    raw = raw.strip()

    # 2. If the model wrapped the JSON in prose, extract the first {...} block
    if not raw.startswith("{"):
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if match:
            raw = match.group(0)

    # 3. Strict parse first; fall back to json_repair for any truncated output
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        repaired = repair_json(raw, return_objects=True)
        if isinstance(repaired, dict) and repaired:
            return repaired
        preview = raw[:500] + ("…" if len(raw) > 500 else "")
        raise ValueError(
            f"Could not parse Gemini response as JSON even after repair.\n\nRaw response:\n{preview}"
        )


# ---------------------------------------------------------------------------
# Ratio calculation  (identical to analyzer.py — no LLM used here)
# ---------------------------------------------------------------------------

def calculate_ratios(financial_data: dict) -> dict:
    """
    Calculate the six financial ratios from the extracted figures.

    Returns a dict with:
      ratios         : dict of ratio_name → value (float or None)
      warnings       : list of human-readable notes about missing values
      extracted_data : the original financial_data dict (pass-through)
    """
    ratios: dict = {}
    warnings: list = []

    def _f(key: str):
        val = financial_data.get(key)
        if val is None:
            return None
        try:
            return float(val)
        except (TypeError, ValueError):
            return None

    rev_curr       = _f("revenue_current")
    rev_prev       = _f("revenue_previous")
    achat_consomme = _f("achat_consomme")

    op_income    = _f("operating_income")
    dna          = _f("depreciation_amortization")
    total_assets          = _f("total_assets")
    total_assets_previous = _f("total_assets_previous")
    curr_assets  = _f("current_assets")
    curr_liab    = _f("current_liabilities")
    total_debt   = _f("total_debt")

    # 1. Revenue Growth = ln(Revenue_t / Revenue_t-1)
    if rev_curr is not None and rev_prev is not None and rev_prev > 0 and rev_curr > 0:
        ratios["revenue_growth"] = math.log(rev_curr / rev_prev)
    else:
        ratios["revenue_growth"] = None
        warnings.append("Revenue Growth: current or previous-year revenue not available (both must be positive).")

    # 2. EBITDA Margin (%) = (Operating Income + D&A) / Revenue
    if op_income is not None and dna is not None and rev_curr:
        ratios["ebitda_margin"] = (op_income + dna) / rev_curr * 100
    else:
        ratios["ebitda_margin"] = None
        warnings.append("EBITDA Margin: operating income or D&A not available.")

    # 3. Gross Margin (%) = (Revenue - Achats consommés) / Revenue
    if achat_consomme is not None and rev_curr:
        ratios["gross_margin"] = (rev_curr - achat_consomme) / rev_curr * 100
    else:
        ratios["gross_margin"] = None
        warnings.append("Gross Margin: revenue or achats consommés not available.")

    # 4. Asset Turnover (×) = Revenue / Average Total Assets(t, t-1)
    if total_assets_previous is not None:
        avg_assets = (total_assets + total_assets_previous) / 2 if total_assets else None
    else:
        avg_assets = total_assets  # fall back to current year only
        if total_assets is not None:
            warnings.append("Asset Turnover: prior-year total assets not found; using current-year assets only.")
    if rev_curr is not None and avg_assets:
        ratios["asset_turnover"] = rev_curr / avg_assets
    else:
        ratios["asset_turnover"] = None
        warnings.append("Asset Turnover: revenue or total assets not available.")

    # 5. Debt-to-Asset (×)
    if total_debt is not None and total_assets:
        ratios["debt_to_asset"] = total_debt / total_assets
    else:
        ratios["debt_to_asset"] = None
        warnings.append("Debt-to-Asset: total debt or total assets not available.")

    # 6. Current Ratio (×)
    if curr_assets is not None and curr_liab:
        ratios["current_ratio"] = curr_assets / curr_liab
    else:
        ratios["current_ratio"] = None
        warnings.append("Current Ratio: current assets or liabilities not available.")

    return {
        "ratios":         ratios,
        "warnings":       warnings,
        "extracted_data": financial_data,
    }
