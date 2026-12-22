import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")


class Settings:
    APP_NAME: str = "ChainTrace — Crypto Transaction Forensics Tool"
    APP_VERSION: str = "1.0.0"

    # Database: supports MySQL ("mysql+pymysql://user:pass@host:3306/crypto_forensics")
    # or zero-config SQLite fallback ("sqlite:///./forensics.db").
    DATABASE_URL: str = os.getenv("DATABASE_URL", f"sqlite:///{(BASE_DIR / 'forensics.db').as_posix()}")

    # Etherscan API v2 (chainid=1 for Ethereum Mainnet)
    ETHERSCAN_API_KEY: str = os.getenv("ETHERSCAN_API_KEY", "")
    ETHERSCAN_BASE_URL: str = os.getenv("ETHERSCAN_BASE_URL", "https://api.etherscan.io/v2/api")
    ETHERSCAN_CHAIN_ID: int = int(os.getenv("ETHERSCAN_CHAIN_ID", "1"))

    # Optional LLM API key for enhanced AI case narrative (deterministic grounded fallback always works)
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")

    # Default forensic thresholds
    MAX_DEFAULT_HOPS: int = 3
    RAPID_PASSTHROUGH_WINDOW_SEC: int = 1800  # 30 minutes
    RAPID_PASSTHROUGH_RATIO: float = 0.75
    FAN_OUT_MIN_RECIPIENTS: int = 4
    FAN_OUT_WINDOW_SEC: int = 3600  # 60 minutes

    DATA_DIR: Path = BASE_DIR / "data"
    EXPORT_DIR: Path = BASE_DIR / "exports"


settings = Settings()
settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
settings.EXPORT_DIR.mkdir(parents=True, exist_ok=True)
