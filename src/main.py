# src/main.py
from src.config import ETLConfig
from src.utils.logging_utils import get_logger
from src.extract.wiki_extract import extract_sp500_wikipedia
from src.extract.sec_extract import download_companyfacts_for_companies
from src.clean.wiki_clean import clean_sp500_wikipedia
from src.clean.sec_clean import build_sec_financials_silver
from src.transform.build_gold import build_gold_dataset

logger = get_logger(__name__)

def run_pipeline():
    config = ETLConfig()

    # 1. Bronze: extract Wikipedia
    logger.info("=== STEP 1: Extract Wikipedia S&P 500 table (bronze) ===")
    raw_wiki_df = extract_sp500_wikipedia(config)

    # 2. Silver: clean Wikipedia table -> companies metadata
    logger.info("=== STEP 2: Clean Wikipedia S&P 500 table (silver) ===")
    companies_silver = clean_sp500_wikipedia(raw_wiki_df, config)

    # 3. Bronze: fetch SEC companyfacts JSON for all CIKs
    logger.info("=== STEP 3: Download SEC companyfacts (bronze) ===")
    download_companyfacts_for_companies(companies_silver, config)

    # 4. Silver: parse SEC companyfacts -> financials table
    logger.info("=== STEP 4: Build SEC financials table (silver) ===")
    financials_silver = build_sec_financials_silver(config)

    # 5. Gold: join metadata + financials, filter, and compute KPIs
    logger.info("=== STEP 5: Build gold analytics dataset ===")
    gold_df = build_gold_dataset(config)

    logger.info("Pipeline finished successfully.")
    logger.info(f"Final gold dataset shape: {gold_df.shape}")


if __name__ == "__main__":
    run_pipeline()
