# src/extract/wiki_extract.py
import requests
import pandas as pd
from io import StringIO

from src.config import ETLConfig
from src.utils.io_utils import save_csv
from src.utils.logging_utils import get_logger

logger = get_logger(__name__)

def extract_sp500_wikipedia(config: ETLConfig) -> pd.DataFrame:
    """
    Extract the S&P 500 components table from Wikipedia.
    We use pandas.read_html on the page HTML.
    """
    logger.info(f"Requesting Wikipedia page: {config.wiki_sp500_url}")
    response = requests.get(
        config.wiki_sp500_url,
        headers={"User-Agent": config.wiki_user_agent},
        timeout=30,
    )
    response.raise_for_status()

    logger.info("Parsing HTML tables from Wikipedia.")
    tables = pd.read_html(StringIO(response.text))

    # Find the table that contains the S&P 500 constituents (has Symbol column)
    target_df = None
    for tbl in tables:
        cols = [str(c).strip().lower() for c in tbl.columns]
        if "symbol" in cols and ("security" in cols or "company" in " ".join(cols)):
            target_df = tbl
            break

    if target_df is None:
        raise ValueError("Could not find S&P 500 constituents table on Wikipedia page.")

    df = target_df
    logger.info(f"Extracted S&P 500 table with shape {df.shape}")

    save_csv(df, config.wiki_raw_path)
    logger.info(f"Saved raw Wikipedia table to {config.wiki_raw_path}")

    return df
