# Company Financials Pipeline (Wikipedia + SEC EDGAR)

Why this approach: For this task I wanted to show real data engineering work, not just repackaging a Kaggle CSV. Pulling live data from Wikipedia (company roster) and the SEC (authoritative filings) lets me demonstrate extraction from two formats (HTML + JSON), handling API etiquette and caching, standardizing schemas across sources, mapping XBRL tags to business metrics, and building a reproducible bronze→silver→gold pipeline. It also keeps the data fresh and traceable back to official filings.

This project demonstrates a data engineering pipeline that:
- Ingests semi-structured web data (Wikipedia S&P 500 table)
- Ingests SEC EDGAR XBRL/JSON company facts
- Cleans, standardizes, and models the data into bronze, silver, and gold layers
- Produces a gold dataset of company financials and KPIs, aligned to the task requirements

The final dataset includes at least 100 companies (up to 200 by default) and the most recent 3 years of financials, where available.

---

## 1. Data Sources

### 1.1 Wikipedia :- List of S&P 500 companies
- URL: `https://en.wikipedia.org/wiki/List_of_S%26P_500_companies`
- Contains: ticker `Symbol`, `Security` (company name), `GICS Sector`, `GICS Sub-Industry`, `Headquarters Location`, `CIK`.
- License: CC BY-SA 3.0 and GFDL (per Wikipedia). Attribution: the page “List of S&P 500 companies” under the above URL.

### 1.2 SEC EDGAR :- CompanyFacts API
- Base: `https://data.sec.gov/api/xbrl/companyfacts/CIK##########.json`
- Provides XBRL-tagged financial statement facts as JSON, one file per CIK.
- Metrics used: revenue, net income, total assets, cash from operations (USD), plus derived KPIs in gold.
- Licensing: Public domain (US government data). SEC requests a descriptive `User-Agent` string (configurable in `ETLConfig.sec_user_agent`).

---

## 2. Architecture (Bronze → Silver → Gold)

### Bronze (raw)
- `data/bronze/sp500_wikipedia_raw.csv`: raw Wikipedia table via `pandas.read_html`.
- `data/bronze/sec_companyfacts/CIK##########.json`: raw SEC CompanyFacts JSON per CIK (cached; reruns skip existing files).

### Silver (cleansed)
- `data/silver/companies_metadata_clean.csv`:
  - Fields: `symbol`, `company_name`, `sector`, `industry`, `hq_location`, `CIK`, `country` (US states normalized to “United States”).
- `data/silver/company_financials_clean.csv`:
  - Fields: `CIK`, `entity_name`, `year`, `revenue`, `net_income`, `total_assets`, `cash_from_operations`.

### Gold (analytics-ready)
- `data/gold/company_financials_gold.csv`:
  - Required: `company_name`, `country`, `industry`, `year`, `revenue`, `revenue_unit`.
  - Additional KPIs: `net_income` (+ unit), `total_assets` (+ unit), `cash_from_operations` (+ unit), `profit_margin`, `revenue_cagr_3yr`.
  - Contains the most recent 3 years per company (if available) and up to the top `max_companies` by latest-year revenue (default 200).

---

## 3. How the Pipeline Works

### Step 1 :- Extract S&P 500 from Wikipedia (Bronze)
- Module: `src/extract/wiki_extract.py`
- Uses `requests` + `pandas.read_html` with a custom User-Agent to fetch and parse the S&P 500 table.
- Saves to `data/bronze/sp500_wikipedia_raw.csv`.

### Step 2 :- Clean S&P 500 table (Silver)
- Module: `src/clean/wiki_clean.py`
- Standardizes column names to snake_case.
- Keeps and renames core fields:
  - `Symbol` -> `symbol`
  - `Security` -> `company_name`
  - `GICS Sector` -> `sector`
  - `GICS Sub-Industry` -> `industry`
  - `Headquarters Location` -> `hq_location`
  - `CIK` -> `CIK`
- Cleans `CIK`, drops rows without CIK.
- Derives `country` from `hq_location` (US states and state names mapped to “United States”; otherwise last token is treated as country).
- Saves to `data/silver/companies_metadata_clean.csv`.

### Step 3 :- Download SEC CompanyFacts JSON (Bronze)
- Module: `src/extract/sec_extract.py`
- For each CIK from the cleaned companies table:
  - Zero-pads to 10 digits.
  - Requests `https://data.sec.gov/api/xbrl/companyfacts/CIK##########.json` with a polite delay.
  - Saves to `data/bronze/sec_companyfacts/CIK##########.json` (skips if already present).

### Step 4 :- Parse SEC CompanyFacts (Silver)
- Module: `src/clean/sec_clean.py`
- Iterates JSON files in `data/bronze/sec_companyfacts`.
- For each company:
  - Reads `facts["us-gaap"]` and extracts USD, annual facts for:
    - Revenue: `Revenues`, `SalesRevenueNet`, `RevenueFromContractWithCustomerExcludingAssessedTax`
    - Net income: `NetIncomeLoss`, `ProfitLoss`
    - Total assets: `Assets`
    - Cash from operations: `NetCashProvidedByUsedInOperatingActivities`, `NetCashProvidedByUsedInOperatingActivitiesContinuingOperations`
  - Filters to fiscal years >= `min_year` (default 2010), annual periods (`fp` in {"FY", "FY "}), and annual forms (10-K/20-F/40-F).
  - Keeps the latest fact per year by end date.
  - Outputs rows to `data/silver/company_financials_clean.csv`.

### Step 5 :- Build Gold Dataset
- Module: `src/transform/build_gold.py`
- Loads silver companies and financials; deduplicates companies by CIK; inner-joins on CIK.
- Keeps latest `n_latest_years` per company (default 3).
- Selects top `max_companies` by latest-year revenue (default 200).
- Computes KPIs: `profit_margin`, `revenue_cagr_3yr` (when year and year-2 revenue exist).
- Adds units (USD) and writes `data/gold/company_financials_gold.csv`.

---

## 4. Running the Pipeline

### Install dependencies
```bash
pip install -r requirements.txt
```

### Run
```bash
python -m src.main
```

---

## 5. Configuration
- `src/config.py`:
  - Directories for bronze/silver/gold
  - Source URLs and User-Agent strings
  - Pipeline parameters: `n_latest_years` (default 3), `max_companies` (default 200), `min_year` (default 2010)

---

## 6. Notes on Data Freshness
- Wikipedia is community-maintained and can lag when index membership changes.
- SEC CompanyFacts reflects the latest filed 10-K/10-Q/20-F; freshness varies by company filing schedules.
