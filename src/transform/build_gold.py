# src/transform/build_gold.py
import pandas as pd

from src.config import ETLConfig
from src.utils.io_utils import load_csv, save_csv
from src.utils.logging_utils import get_logger

logger = get_logger(__name__)

def _select_latest_years(df: pd.DataFrame, n_latest_years: int) -> pd.DataFrame:
    """
    Keep up to n_latest_years per company (per CIK), based on the most recent years
    available for that company. This avoids dropping companies whose latest year
    differs from the global max year.
    """
    working = df.dropna(subset=["year"]).copy()
    working["year"] = working["year"].astype(int)
    working = working.sort_values(["CIK", "year"], ascending=[True, False])
    trimmed = working.groupby("CIK").head(n_latest_years)
    logger.info(
        f"Restricted to latest {n_latest_years} years per company. "
        f"Rows before: {len(df)}, after: {len(trimmed)}; "
        f"unique companies: {trimmed['CIK'].nunique()}"
    )
    return trimmed

def _select_top_companies(df: pd.DataFrame, max_companies: int) -> pd.DataFrame:
    """
    Select up to max_companies companies using revenue from each company's latest
    available year (after per-company year trimming).
    """
    latest_per_company = (
        df.sort_values(["CIK", "year"])
        .groupby("CIK")
        .tail(1)
        .dropna(subset=["revenue"])
    )
    top_ciks = (
        latest_per_company.sort_values("revenue", ascending=False)["CIK"]
        .head(max_companies)
        .unique()
    )
    logger.info(
        f"Selected {len(top_ciks)} top companies by latest-year revenue. "
        f"Max allowed: {max_companies}."
    )
    return df[df["CIK"].isin(top_ciks)].copy()

def _compute_kpis(df: pd.DataFrame) -> pd.DataFrame:
    """
    Compute optional KPIs:
      - profit_margin = net_income / revenue
      - revenue_cagr_3yr = (rev_t / rev_t-2)^(1/2) - 1 (where possible)
    Assumes revenue is in USD, not scaled yet; we will just keep it as is and
    label revenue_unit = 'USD'.
    """
    df = df.copy()
    df["profit_margin"] = df["net_income"] / df["revenue"]

    # Compute 3-year CAGR per company
    cagr_list = []
    for cik, grp in df.groupby("CIK"):
        grp = grp.sort_values("year")
        rev = grp.set_index("year")["revenue"]
        cagr_vals = {}
        for year in rev.index:
            prev_year = year - 2
            if prev_year in rev.index and rev.loc[prev_year] > 0 and rev.loc[year] > 0:
                cagr = (rev.loc[year] / rev.loc[prev_year]) ** (1/2) - 1
                cagr_vals[year] = cagr
        for idx, row in grp.iterrows():
            year = row["year"]
            cagr_list.append({
                "CIK": cik,
                "year": year,
                "revenue_cagr_3yr": cagr_vals.get(year)
            })

    cagr_df = pd.DataFrame(cagr_list)
    if not cagr_df.empty:
        df = df.merge(cagr_df, on=["CIK", "year"], how="left")
    else:
        df["revenue_cagr_3yr"] = None

    return df

def build_gold_dataset(config: ETLConfig) -> pd.DataFrame:
    """
    Build the final analytics-ready dataset (gold layer) with:
    - company_name, country, industry,
    - year,
    - revenue (+ unit) and 3-5 additional KPIs (+ units).
    """
    companies = load_csv(config.companies_silver_path)
    financials = load_csv(config.financials_silver_path)

    logger.info(f"Loaded companies metadata: {companies.shape}")
    logger.info(f"Loaded financials: {financials.shape}")

    # Deduplicate companies by CIK to avoid multiple share-classes producing duplicate rows
    before_companies = len(companies)
    companies = (
        companies
        .drop_duplicates(subset=["CIK"], keep="first")
        .reset_index(drop=True)
    )
    logger.info(
        f"Deduplicated companies on CIK: {before_companies} -> {len(companies)} rows."
    )

    # Merge on CIK
    df = financials.merge(companies, on="CIK", how="inner")
    logger.info(f"Merged companies + financials: {df.shape}")

    # Keep useful columns 
    cols = [
        "CIK", "company_name", "industry", "country",
        "year", "revenue", "net_income", "total_assets", "cash_from_operations"
    ]
    df = df[cols].copy()

    # Ensure one row per company-year after merge (in case of lingering duplicates)
    before_dups = len(df)
    df = df.drop_duplicates(subset=["CIK", "year"])
    if before_dups != len(df):
        logger.info(
            f"Dropped {before_dups - len(df)} duplicate company-year rows after merge."
        )

   
    df = _select_latest_years(df, n_latest_years=config.n_latest_years)

    df = _select_top_companies(df, max_companies=config.max_companies)
 
    df = _compute_kpis(df)

    # Add unit columns
    df["revenue_unit"] = "USD"
    df["net_income_unit"] = "USD"
    df["total_assets_unit"] = "USD"
    df["cash_from_operations_unit"] = "USD"

    # Reorder columns
    final_cols = [
        "company_name",
        "country",
        "industry",
        "year",
        "revenue",
        "revenue_unit",
        "net_income",
        "net_income_unit",
        "total_assets",
        "total_assets_unit",
        "cash_from_operations",
        "cash_from_operations_unit",
        "profit_margin",
        "revenue_cagr_3yr"
    ]
    df = df[final_cols].sort_values(["company_name", "year"])

    save_csv(df, config.gold_output_path)
    logger.info(f"Saved gold dataset to {config.gold_output_path} with shape {df.shape}")

    return df
