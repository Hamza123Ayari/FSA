"""
analyzer.py
-----------
Two responsibilities:
  1. extract_financial_data() — calls GPT-4o to read the financial statement
     (text and/or images) and return raw financial figures as JSON.
  2. calculate_ratios()       — derives the six target ratios from those figures.
"""

import json
from openai import OpenAI


# ---------------------------------------------------------------------------
# LLM extraction
# ---------------------------------------------------------------------------

_SYSTEM_PROMPT = """You are a senior financial analyst with expertise in reading \
financial statements written in French, English, Arabic, or any other language.

Your task is to extract specific financial line items from the provided financial statement.

Common French / Moroccan (CGNC) accounting terminology you may encounter:
  • Chiffre d'affaires / Produits d'exploitation          → Revenue
  • Marge brute / Résultat brut                           → Gross Profit
  • Résultat d'exploitation                               → Operating Income (EBIT)
  • Dotations aux amortissements et provisions            → Depreciation & Amortization
  • EBITDA / EBE (Excédent Brut d'Exploitation)          → EBITDA
  • Total actif / Total de l'actif                        → Total Assets
  • Actif circulant / Actif courant                       → Current Assets
  • Passif circulant / Dettes à court terme               → Current Liabilities
  • Dettes de financement / Emprunts et dettes financières → Long-term Financial Debt
  • Trésorerie passif / Concours bancaires                → Short-term Bank Debt
  • Total dettes financières (court + long terme)         → Total Debt

Return ONLY a JSON object with these exact keys (use null for any value not found):
{
  "revenue_current":             <number|null>,   // Revenue — most recent fiscal year
  "revenue_previous":            <number|null>,   // Revenue — prior fiscal year
  "gross_profit":                <number|null>,   // Gross Profit — most recent year
  "ebitda":                      <number|null>,   // EBITDA / EBE — most recent year (null if not stated)
  "operating_income":            <number|null>,   // Operating Income / EBIT — most recent year
  "depreciation_amortization":   <number|null>,   // D&A — most recent year
  "total_assets":                <number|null>,   // Total Assets — most recent year
  "current_assets":              <number|null>,   // Current Assets — most recent year
  "current_liabilities":         <number|null>,   // Current Liabilities — most recent year
  "total_debt":                  <number|null>,   // Total Financial Debt (all borrowings) — most recent year
  "currency":                    "<string>",      // e.g. "MAD", "EUR", "USD"
  "fiscal_year":                 "<string>",      // Most recent fiscal year, e.g. "2022"
  "unit":                        "<string>",      // e.g. "units", "thousands", "millions"
  "notes":                       "<string>"       // Any important extraction caveats
}

Rules:
  • Return pure numbers — no currency symbols, thousand separators, or spaces.
    Example: 1 234 567,89 MAD → 1234567.89
  • When a statement shows two columns (current year left / right, prior year right / left),
    use the column corresponding to the MOST RECENT period for "current" fields.
  • Do NOT confuse subtotals with grand totals.
  • If "total_debt" is not directly stated, sum all financial borrowings
    (long-term loans + short-term bank credit lines).
  • If EBITDA is not stated but Operating Income and D&A are available, leave ebitda as null;
    the calling code will compute it.
"""


def extract_financial_data(content: dict, api_key: str, model: str = "gpt-4o") -> dict:
    """
    Send the extracted PDF content (text + images) to GPT-4o and receive a
    structured JSON with the required financial figures.
    """
    client = OpenAI(api_key=api_key)

    user_content = []

    for page in content["pages"]:
        if page["type"] == "text":
            user_content.append({
                "type": "text",
                "text": f"\n--- Page {page['page']} (text) ---\n{page['content']}\n",
            })
        else:
            user_content.append({
                "type": "text",
                "text": f"\n--- Page {page['page']} (scanned image) ---",
            })
            user_content.append({
                "type": "image_url",
                "image_url": {
                    "url": f"data:image/png;base64,{page['content']}",
                    "detail": "high",   # needed for small numbers in financial tables
                },
            })

    user_content.append({
        "type": "text",
        "text": (
            "\nPlease extract all required financial figures from the statement above "
            "and return the JSON object as specified in the system prompt."
        ),
    })

    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user",   "content": user_content},
        ],
        response_format={"type": "json_object"},
        max_tokens=2000,
        temperature=0,   # deterministic for data extraction
    )

    return json.loads(response.choices[0].message.content)


# ---------------------------------------------------------------------------
# Ratio calculation
# ---------------------------------------------------------------------------

def calculate_ratios(financial_data: dict) -> dict:
    """
    Calculate the six financial ratios from the extracted figures.

    Returns a dict with:
      ratios   : dict of ratio_name → value (float or None)
      warnings : list of human-readable notes about missing / derived values
      extracted_data : the original financial_data dict (pass-through)
    """
    ratios: dict = {}
    warnings: list = []

    def _f(key: str):
        """Safely convert a value to float; return None on failure."""
        val = financial_data.get(key)
        if val is None:
            return None
        try:
            return float(val)
        except (TypeError, ValueError):
            return None

    rev_curr   = _f("revenue_current")
    rev_prev   = _f("revenue_previous")
    gross_profit = _f("gross_profit")
    ebitda     = _f("ebitda")
    op_income  = _f("operating_income")
    dna        = _f("depreciation_amortization")
    total_assets = _f("total_assets")
    curr_assets  = _f("current_assets")
    curr_liab    = _f("current_liabilities")
    total_debt   = _f("total_debt")

    # ------------------------------------------------------------------
    # 1. Revenue Growth (%)  = (Rev_t − Rev_t-1) / |Rev_t-1| × 100
    # ------------------------------------------------------------------
    if rev_curr is not None and rev_prev is not None and rev_prev != 0:
        ratios["revenue_growth"] = (rev_curr - rev_prev) / abs(rev_prev) * 100
    else:
        ratios["revenue_growth"] = None
        warnings.append("Revenue Growth: current or previous-year revenue not available.")

    # ------------------------------------------------------------------
    # 2. EBITDA Margin (%) = EBITDA / Revenue × 100
    #    If EBITDA is not stated, approximate as Operating Income + D&A
    # ------------------------------------------------------------------
    ebitda_used = ebitda
    if ebitda_used is None and op_income is not None and dna is not None:
        ebitda_used = op_income + dna
        warnings.append(
            "EBITDA was not explicitly stated; approximated as Operating Income + D&A."
        )
    if ebitda_used is not None and rev_curr:
        ratios["ebitda_margin"] = ebitda_used / rev_curr * 100
    else:
        ratios["ebitda_margin"] = None
        warnings.append("EBITDA Margin: EBITDA or revenue not available.")

    # ------------------------------------------------------------------
    # 3. Gross Margin (%) = Gross Profit / Revenue × 100
    # ------------------------------------------------------------------
    if gross_profit is not None and rev_curr:
        ratios["gross_margin"] = gross_profit / rev_curr * 100
    else:
        ratios["gross_margin"] = None
        warnings.append("Gross Margin: gross profit or revenue not available.")

    # ------------------------------------------------------------------
    # 4. Asset Turnover (×) = Revenue / Total Assets
    # ------------------------------------------------------------------
    if rev_curr is not None and total_assets:
        ratios["asset_turnover"] = rev_curr / total_assets
    else:
        ratios["asset_turnover"] = None
        warnings.append("Asset Turnover: revenue or total assets not available.")

    # ------------------------------------------------------------------
    # 5. Debt-to-Asset (×) = Total Debt / Total Assets
    # ------------------------------------------------------------------
    if total_debt is not None and total_assets:
        ratios["debt_to_asset"] = total_debt / total_assets
    else:
        ratios["debt_to_asset"] = None
        warnings.append("Debt-to-Asset: total debt or total assets not available.")

    # ------------------------------------------------------------------
    # 6. Current Ratio (×) = Current Assets / Current Liabilities
    # ------------------------------------------------------------------
    if curr_assets is not None and curr_liab:
        ratios["current_ratio"] = curr_assets / curr_liab
    else:
        ratios["current_ratio"] = None
        warnings.append("Current Ratio: current assets or liabilities not available.")

    return {
        "ratios": ratios,
        "warnings": warnings,
        "extracted_data": financial_data,
    }
