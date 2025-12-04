# src/config.py
from dataclasses import dataclass
from pathlib import Path

@dataclass
class ETLConfig:
    # Base directories
    project_root: Path = Path(__file__).resolve().parents[1]
    
    # Data dirs
    bronze_dir: Path = project_root / "data" / "bronze"
    silver_dir: Path = project_root / "data" / "silver"
    gold_dir: Path = project_root / "data" / "gold"

    # Bronze layer files
    wiki_raw_path: Path = bronze_dir / "sp500_wikipedia_raw.csv"
    sec_companyfacts_dir: Path = bronze_dir / "sec_companyfacts"

    # Silver layer files
    companies_silver_path: Path = silver_dir / "companies_metadata_clean.csv"
    financials_silver_path: Path = silver_dir / "company_financials_clean.csv"

    # Gold layer files
    gold_output_path: Path = gold_dir / "company_financials_gold.csv"

    # Wikipedia source
    wiki_sp500_url: str = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
    wiki_user_agent: str = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/117.0 Safari/537.36"
    )

    # EDGAR API configuration
    sec_base_url: str = "https://data.sec.gov/api/xbrl/companyfacts"
    
    sec_user_agent: str = "Diksha Prasad (dikshakrishnaprasad@gmail.com)"

    # Pipeline parameters
    n_latest_years: int = 3
    max_companies: int = 200  
    min_year: int = 2010      # ignore very old data
