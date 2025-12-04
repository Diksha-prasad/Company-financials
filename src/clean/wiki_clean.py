# src/clean/wiki_clean.py
import re
import pandas as pd

from src.config import ETLConfig
from src.utils.io_utils import save_csv
from src.utils.logging_utils import get_logger

logger = get_logger(__name__)

US_STATE_CODES = {
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA",
    "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD",
    "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ",
    "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC",
    "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY",
    "DC"
}

# Also treat full state names as United States so country does not appear as a state
US_STATE_NAMES = {
    "alabama", "alaska", "arizona", "arkansas", "california", "colorado", "connecticut",
    "delaware", "florida", "georgia", "hawaii", "idaho", "illinois", "indiana", "iowa",
    "kansas", "kentucky", "louisiana", "maine", "maryland", "massachusetts", "michigan",
    "minnesota", "mississippi", "missouri", "montana", "nebraska", "nevada",
    "new hampshire", "new jersey", "new mexico", "new york", "north carolina",
    "north dakota", "ohio", "oklahoma", "oregon", "pennsylvania", "rhode island",
    "south carolina", "south dakota", "tennessee", "texas", "utah", "vermont",
    "virginia", "washington", "west virginia", "wisconsin", "wyoming", "district of columbia"
}

def _standardize_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    # Ensure column labels are strings before string operations
    df.columns = (
        pd.Index([str(c) for c in df.columns])
        .str.strip()
        .str.lower()
        .str.replace(r"[^0-9a-zA-Z]+", "_", regex=True)
        .str.strip("_")
    )
    return df

def _derive_country_from_hq(location: str) -> str:
    """
    Attempt to infer the country from the 'Headquarters Location' string.
    - If last token is a US state code, country = United States
    - Else, treat last token as country name.
    """
    if not isinstance(location, str) or not location.strip():
        return "Unknown"

    parts = [p.strip() for p in location.split(",") if p.strip()]
    if not parts:
        return "Unknown"

    last = parts[-1]
    last_lower = last.lower()
    if last in US_STATE_CODES or last_lower in US_STATE_NAMES:
        return "United States"
    return last

def clean_sp500_wikipedia(raw_df: pd.DataFrame, config: ETLConfig) -> pd.DataFrame:
    """
    Clean the raw S&P 500 constituents table from Wikipedia.
    Output columns:
        symbol, company_name, gics_sector, gics_sub_industry,
        hq_location, cik, country
    """
    logger.info("Standardizing column names for Wikipedia table.")
    df = _standardize_columns(raw_df)

    required_cols = ["symbol", "security", "gics_sector", "gics_sub_industry", "headquarters_location", "cik"]
    for col in required_cols:
        if col not in df.columns:
            raise KeyError(f"Expected column '{col}' in Wikipedia table after cleaning.")

    df = df[required_cols].copy()
    df.rename(columns={
        "security": "company_name",
        "headquarters_location": "hq_location",
        "gics_sector": "sector",
        "gics_sub_industry": "industry",
        "cik": "CIK"
    }, inplace=True)

    # Basic cleaning
    for col in ["symbol", "company_name", "sector", "industry", "hq_location"]:
        df[col] = df[col].astype(str).str.strip()

    # Clean CIK to int-like
    df["CIK"] = df["CIK"].astype(str).str.strip()
    df["CIK"] = df["CIK"].str.replace(r"[^0-9]", "", regex=True)
    df["CIK"] = df["CIK"].replace("", pd.NA)

    # Drop rows without CIK (cannot map to SEC)
    before = len(df)
    df = df.dropna(subset=["CIK"])
    after = len(df)
    logger.info(f"Dropped {before - after} rows without CIK. Remaining: {after}")

    # Derive country
    logger.info("Deriving country from HQ location.")
    df["country"] = df["hq_location"].apply(_derive_country_from_hq)

    # Remove footnote markers in names like 'Company A[1]'
    df["company_name"] = df["company_name"].str.replace(r"\[\w+\]", "", regex=True).str.strip()

    save_csv(df, config.companies_silver_path)
    logger.info(f"Saved cleaned companies metadata to {config.companies_silver_path}")

    return df
