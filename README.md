# 📊 Financial Statement Ratio Analyzer

A **100% free** Streamlit web application that reads PDF financial statements — whether digitally typed or fully scanned — and automatically computes six standard financial ratios using **Tesseract OCR** (local) and **Google Gemini** (free-tier API).

---

## ✨ Key Features

- **Handles any PDF type** — native text PDFs and fully scanned/image-only PDFs
- **Multilingual** — French (CGNC / Tunisian / Moroccan), English, Arabic
- **Zero cost** — OCR runs locally; Gemini free tier covers the LLM step
- **Human-in-the-loop** — all extracted figures are editable before ratios are computed
- **Export** — download results as JSON or CSV

---

## 🗂️ Project Structure

```
PFE/
├── app_free.py           # 🖥️  Streamlit UI  (main entry point — FREE version)
├── extractor_free.py     # 📄  PDF → plain text  (PyMuPDF + Tesseract OCR)
├── analyzer_free.py      # 🧠  Gemini extraction + ratio calculation
├── requirements_free.txt # 📦  Python dependencies for the free version
│
├── app.py                # 🖥️  Streamlit UI  (GPT-4o paid version)
├── extractor.py          # 📄  PDF → text + base64 images  (PyMuPDF)
├── analyzer.py           # 🧠  GPT-4o Vision extraction + ratio calculation
├── requirements.txt      # 📦  Python dependencies for the paid version
│
├── .env.example          # 🔑  API key template
├── .gitignore
└── financial statement example/
    └── Etats financiers 2022 SMPA provisoire.pdf
```

---

## 🔄 Application Flow

```mermaid
flowchart TD
    A([👤 User uploads PDF]) --> B

    subgraph EXTRACT["📄 Step 1 — PDF Extraction  (extractor_free.py)"]
        B[PyMuPDF opens PDF\npage by page]
        B --> C{Page has\n≥ 50 chars\nof text?}
        C -- Yes --> D[Use native text\ndirectly]
        C -- No  --> E[Render page to PNG\nat 2× scale / 144 DPI]
        E --> F[Tesseract OCR\nfra+eng — psm 3 oem 3]
        F --> G[OCR plain text]
        D --> H[Concatenate all pages\ninto combined_text]
        G --> H
    end

    subgraph LLM["🧠 Step 2 — AI Extraction  (analyzer_free.py)"]
        H --> I[Send combined_text\n+ system prompt\nto Google Gemini]
        I --> J{Valid\nJSON?}
        J -- Yes --> K[Structured financial\nfigures dict]
        J -- No  --> L[json_repair\nrebuilds truncated JSON]
        L --> K
    end

    subgraph REVIEW["✏️ Step 2b — Human Review  (app_free.py)"]
        K --> M[Pre-fill editable\nnumber_input fields]
        M --> N([👤 User adjusts\nany wrong figures])
        N --> O[adjusted_data dict]
    end

    subgraph RATIOS["📐 Step 3 — Ratio Calculation  (analyzer_free.py)"]
        O --> P1["Revenue Growth\nln(Rt / Rt-1) × 100"]
        O --> P2["EBITDA Margin\n(EBIT + D&A) / Revenue"]
        O --> P3["Gross Margin\n(Revenue − Achats consommés) / Revenue"]
        O --> P4["Asset Turnover\nRevenue / avg(Assets_t, Assets_t-1)"]
        O --> P5["Debt-to-Asset\nTotal Debt / Total Assets × 100"]
        O --> P6["Current Ratio\nCurrent Assets / Current Liabilities"]
    end

    subgraph OUTPUT["📊 Output  (app_free.py)"]
        P1 & P2 & P3 & P4 & P5 & P6 --> Q[Metric cards\nin Streamlit UI]
        Q --> R1[⬇️ Download JSON]
        Q --> R2[⬇️ Download CSV]
    end
```

---

## 🔢 Ratio Formulas

| # | Ratio | Formula | Display |
|---|---|---|---|
| 1 | **Revenue Growth** | $\ln\!\left(\dfrac{R_t}{R_{t-1}}\right) \times 100$ | % |
| 2 | **EBITDA Margin** | $\dfrac{\text{EBIT} + \text{D\&A}}{R_t} \times 100$ | % |
| 3 | **Gross Margin** | $\dfrac{R_t - \text{Achats consommés}}{R_t} \times 100$ | % |
| 4 | **Asset Turnover** | $\dfrac{R_t}{\frac{A_t + A_{t-1}}{2}}$ | × |
| 5 | **Debt-to-Asset** | $\dfrac{\text{Total Debt}}{A_t} \times 100$ | % |
| 6 | **Current Ratio** | $\dfrac{\text{Current Assets}}{\text{Current Liabilities}}$ | × |

> **EBITDA** is always computed as Operating Income + D&A and is never extracted directly from the statement.

---

## 🏗️ Data Extraction Pipeline

```mermaid
sequenceDiagram
    participant U  as 👤 User
    participant APP as app_free.py
    participant EXT as extractor_free.py
    participant TESS as Tesseract OCR
    participant GEM as Google Gemini
    participant CALC as calculate_ratios()

    U->>APP: Upload PDF
    APP->>EXT: extract_pdf_content_free(pdf_path)
    loop Each page
        EXT->>EXT: PyMuPDF — get_text()
        alt text_len ≥ 50
            EXT->>EXT: Keep native text
        else scanned page
            EXT->>EXT: Render PNG at 2× scale
            EXT->>TESS: image_to_string(fra+eng)
            TESS-->>EXT: OCR text
        end
    end
    EXT-->>APP: combined_text

    APP->>GEM: generate_content(combined_text + system_prompt)
    GEM-->>APP: JSON with 12 financial fields
    APP->>U: Show editable input fields (pre-filled)
    U->>APP: Adjust any wrong values
    APP->>CALC: calculate_ratios(adjusted_data)
    CALC-->>APP: 6 ratios + warnings
    APP->>U: Display metric cards + export buttons
```

---

## 📦 Extracted Financial Fields

| JSON key | Description |
|---|---|
| `revenue_current` | Revenue — most recent fiscal year |
| `revenue_previous` | Revenue — prior fiscal year |
| `achat_consomme` | Achats consommés (consumed purchases / COGS) |
| `operating_income` | Operating Income / EBIT |
| `depreciation_amortization` | Depreciation & Amortization |
| `total_assets` | Total Assets — current year |
| `total_assets_previous` | Total Assets — prior year |
| `current_assets` | Current / Circulating Assets |
| `current_liabilities` | Current Liabilities |
| `total_debt` | Total Financial Debt (all borrowings) |
| `currency` | e.g. `MAD`, `TND`, `EUR` |
| `fiscal_year` | e.g. `2022` |
| `unit` | e.g. `units`, `thousands`, `millions` |

---

## 🚀 Setup & Run

### Prerequisites

| Tool | Purpose | Link |
|---|---|---|
| Python 3.11+ | Runtime | https://python.org |
| Tesseract 5.x | Local OCR | [UB-Mannheim installer](https://github.com/UB-Mannheim/tesseract/wiki) |
| Google Gemini API key | Free LLM | [aistudio.google.com](https://aistudio.google.com/app/apikey) |

### 1 — Install Tesseract

Download the Windows installer. During setup, enable the **French** and **English** language packs.
Default install path: `C:\Program Files\Tesseract-OCR\tesseract.exe`

### 2 — Install Python packages

```bash
pip install -r requirements_free.txt
```

### 3 — Configure API key

```bash
copy .env.example .env
# then edit .env and add:  GEMINI_API_KEY=your_key_here
```

Or simply paste the key into the sidebar when the app is running.

### 4 — Launch

```bash
python -m streamlit run app_free.py
```

Open **http://localhost:8501** in your browser.

---

## 🤖 Supported Gemini Models

| Model | Notes |
|---|---|
| `gemini-2.5-flash` | ⭐ Default — latest stable, free tier |
| `gemini-3-flash-preview` | Newest preview generation |
| `gemini-2.5-flash-lite` | Lighter/faster 2.5 variant |
| `gemini-3.1-flash-lite-preview` | Lightest 3.x variant |
| `gemini-2.0-flash` | Previous generation fallback |
| `gemini-1.5-flash` | Older fallback |

> Thinking is disabled (`thinking_budget=0`) to prevent the model from consuming the output token budget on internal reasoning — this ensures the full JSON is always returned.

---

## 💡 OCR Tips

| Situation | Recommendation |
|---|---|
| French financial statements | Use `fra+eng` (default) |
| Arabic statements | Add `ara`: set language to `ara+fra+eng` |
| Poor scan quality | The 2× scale render (144 DPI) usually handles it |
| Missing language pack | Rerun the Tesseract installer and tick the language |

---

## 💰 Cost

| Component | Cost |
|---|---|
| Tesseract OCR | **Free** — runs locally |
| Google Gemini 2.5 Flash | **Free** — 500 req/day, 1M tokens/day on free tier |
| Total | **$0** |

---

## 🗃️ Paid Alternative (GPT-4o Version)

A second version using **GPT-4o Vision** is also included (`app.py` / `extractor.py` / `analyzer.py`).
It sends page images directly to the model — no Tesseract required — but costs ~$0.20–$0.50 per report.

```bash
# Set OPENAI_API_KEY in .env, then:
python -m streamlit run app.py
```
