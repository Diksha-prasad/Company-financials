# src/extract/sec_extract.py
import json
from pathlib import Path
import time
import requests
from typing import Union
import pandas as pd

from src.config import ETLConfig
from src.utils.io_utils import ensure_dir
from src.utils.logging_utils import get_logger

logger = get_logger(__name__)

def _cik_to_padded(cik: Union[int, str]) -> str:
    """CIK must be 10-digit zero-padded string for the API."""
    return str(cik).split('.')[0].zfill(10)

def download_companyfacts_for_companies(companies_df: pd.DataFrame, config: ETLConfig) -> None:
    """
    For each distinct CIK in the companies metadata, download the SEC companyfacts JSON.
    Files are stored in bronze/sec_companyfacts/CIK##########.json
    """
    ensure_dir(config.sec_companyfacts_dir)

    if "CIK" in companies_df.columns:
        cik_col = "CIK"
    elif "Cik" in companies_df.columns:
        cik_col = "Cik"
    else:
        raise KeyError("Expected a 'CIK' column in Wikipedia table.")

    unique_ciks = companies_df[cik_col].dropna().unique()
    logger.info(f"Found {len(unique_ciks)} unique CIKs to fetch from SEC.")

    headers = {"User-Agent": config.sec_user_agent}

    for i, cik in enumerate(unique_ciks, start=1):
        padded_cik = _cik_to_padded(cik)
        out_path = config.sec_companyfacts_dir / f"CIK{padded_cik}.json"

        if out_path.exists():
            logger.debug(f"Skipping existing companyfacts for CIK {padded_cik}")
            continue

        url = f"{config.sec_base_url}/CIK{padded_cik}.json"
        logger.info(f"[{i}/{len(unique_ciks)}] GET {url}")
        resp = requests.get(url, headers=headers, timeout=30)

        if resp.status_code == 200:
            data = resp.json()
            out_path.write_text(json.dumps(data))
            logger.debug(f"Saved companyfacts for CIK {padded_cik}")
        else:
            logger.warning(f"Failed to fetch companyfacts for CIK {padded_cik}: {resp.status_code}")

      
        time.sleep(0.2)
