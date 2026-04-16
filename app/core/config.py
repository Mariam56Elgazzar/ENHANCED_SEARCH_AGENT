import os
from dataclasses import dataclass
from dotenv import load_dotenv


# Load environment variables from .env
load_dotenv()


@dataclass(frozen=True)
class Settings:
    # =========================
    # App Info
    # =========================
    APP_NAME: str = "DATA2DASH"
    APP_ENV: str = os.getenv("APP_ENV", "development")

    # =========================
    # API Keys
    # =========================
    GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
    SEMANTIC_SCHOLAR_API_KEY: str = os.getenv("SEMANTIC_SCHOLAR_API_KEY", "")

    # =========================
    # Models
    # =========================
    CHAT_MODEL: str = os.getenv("CHAT_MODEL", "llama-3.3-70b-versatile")
    FAST_MODEL: str = os.getenv("FAST_MODEL", "llama-3.1-8b-instant")

    # =========================
    # Search Settings
    # =========================
    DEFAULT_PAGE_SIZE: int = int(os.getenv("DEFAULT_PAGE_SIZE", 10))
    MAX_RESULTS: int = int(os.getenv("MAX_RESULTS", 50))
    TREND_DAYS: int = int(os.getenv("TREND_DAYS", 30))

    # =========================
    # Ranking Weights
    # =========================
    WEIGHT_RELEVANCE: float = 0.65
    WEIGHT_RECENCY: float = 0.15
    WEIGHT_CITATIONS: float = 0.15
    WEIGHT_SOURCE_CONFIDENCE: float = 0.05

    # =========================
    # Source Confidence Scores
    # =========================
    SOURCE_CONFIDENCE = {
        "arxiv": 0.85,
        "semantic_scholar": 0.95,
        "openalex": 0.90
    }

    # =========================
    # Validation
    # =========================
    def validate(self) -> None:
        if not self.GROQ_API_KEY:
            raise ValueError("❌ GROQ_API_KEY is missing in .env file")


# Create global settings instance
settings = Settings()

# Validate config at startup
settings.validate()