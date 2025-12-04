# src/clean/sec_clean.py
import json
from pathlib import Path
from typing import Dict, Any, List, Optional

import pandas as pd

from src.config import ETLConfig
from src.utils.io_utils import save_csv
from src.utils.logging_utils import get_logger

logger = get_logger(__name__)

# Mapping of the metrics to potential US-GAAP tags
US_GAAP_TAGS = {
    "revenue": [
        "Revenues",
        "SalesRevenueNet",
        "RevenueFromContractWithCustomerExcludingAssessedTax"
    ],
    "net_income": [
        "NetIncomeLoss",
        "ProfitLoss"
    ],
    "total_assets": [
        "Assets"
    ],
    "cash_from_operations": [
        "NetCashProvidedByUsedInOperatingActivities",
        "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"
    ],
}

def _load_companyfacts_json(path: Path) -> Optional[Dict[str, Any]]:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError:
        logger.warning(f"Failed to parse JSON at {path}")
        return None

def _extract_metric_series(concept_data: Dict[str, Any], min_year: int) -> List[Dict[str, Any]]:
    """
    Given a concept object under facts['us-gaap'][tag], extract USD facts for FY (annual) periods.
    The structure under units['USD'] is a list of facts where each fact has keys like:
      - 'val', 'fy', 'fp', 'form', 'start', 'end', ...
    I keep only 10-K / 20-F filings with 'fp' in {'FY', 'FY '} and fy >= min_year.
    """
    if "units" not in concept_data or "USD" not in concept_data["units"]:
        return []

    facts = concept_data["units"]["USD"]
    records: List[Dict[str, Any]] = []

    for fact in facts:
        fy = fact.get("fy")
        fp = fact.get("fp")
        form = fact.get("form", "")

        if fy is None:
            continue
        try:
            fy_int = int(fy)
        except ValueError:
            continue

        if fy_int < min_year:
            continue

        # Annual filings only
        if fp not in ("FY", "FY "):
            continue

        if not any(form.startswith(ft) for ft in ("10-K", "20-F", "40-F")):
            continue

        records.append({
            "year": fy_int,
            "value": fact.get("val"),
            "accn": fact.get("accn"),
            "form": form,
            "start": fact.get("start"),
            "end": fact.get("end"),
        })

    # For each year, keep the latest fact (by end date)
    df = pd.DataFrame(records)
    if df.empty:
        return []

    df = df.sort_values(["year", "end"]).drop_duplicates(["year"], keep="last")
    return df.to_dict(orient="records")

def _extract_company_metrics(companyfacts: Dict[str, Any], cik: str, min_year: int) -> List[Dict[str, Any]]:
    """
    For one companyfacts JSON, extract multiple metrics across years.
    Returns a list of rows: dicts with cik, entity_name, year, revenue, net_income, ...
    """
    facts_usgaap = companyfacts.get("facts", {}).get("us-gaap", {})
    entity_name = companyfacts.get("entityName", "")

  
    metric_year_maps: Dict[str, Dict[int, float]] = {}

    for metric_name, possible_tags in US_GAAP_TAGS.items():
        values_by_year: Dict[int, float] = {}
        for tag in possible_tags:
            concept = facts_usgaap.get(tag)
            if not concept:
                continue
            records = _extract_metric_series(concept, min_year=min_year)
            for rec in records:
                year = rec["year"]
                val = rec["value"]
                if val is None:
                    continue
                try:
                    val_float = float(val)
                except (TypeError, ValueError):
                    continue
               
                values_by_year[year] = val_float

        metric_year_maps[metric_name] = values_by_year

    # gather all years present in at least revenue
    years = sorted(metric_year_maps.get("revenue", {}).keys())
    if not years:
        return []

    rows: List[Dict[str, Any]] = []
    for year in years:
        row: Dict[str, Any] = {
            "CIK": cik,
            "entity_name": entity_name,
            "year": year,
        }
        for metric_name, year_map in metric_year_maps.items():
            row[metric_name] = year_map.get(year)
        rows.append(row)

    return rows

def build_sec_financials_silver(config: ETLConfig) -> pd.DataFrame:
    """
    Iterate over all companyfacts JSON files in bronze/sec_companyfacts,
    extract metrics, and build a clean financials table in silver.
    """
    sec_dir = config.sec_companyfacts_dir
    all_rows: List[Dict[str, Any]] = []

    json_files = list(sec_dir.glob("CIK*.json"))
    logger.info(f"Parsing {len(json_files)} SEC companyfacts JSON files.")

    for i, path in enumerate(json_files, start=1):
        cik = path.stem.replace("CIK", "")
        if not cik:
            continue
        companyfacts = _load_companyfacts_json(path)
        if companyfacts is None:
            continue

        rows = _extract_company_metrics(companyfacts, cik=cik, min_year=config.min_year)
        if not rows:
            logger.debug(f"No usable metrics for CIK {cik}")
            continue

        all_rows.extend(rows)

        if i % 50 == 0:
            logger.info(f"Processed {i}/{len(json_files)} JSON files...")

    if not all_rows:
        logger.warning("No financial records extracted from SEC companyfacts.")
        df = pd.DataFrame(columns=["CIK", "entity_name", "year"] + list(US_GAAP_TAGS.keys()))
    else:
        df = pd.DataFrame(all_rows)

    logger.info(f"Built SEC financials table with shape {df.shape}")
    save_csv(df, config.financials_silver_path)
    logger.info(f"Saved cleaned financials to {config.financials_silver_path}")

    return df
