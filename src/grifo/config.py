from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    inlabs_email: str = ""
    inlabs_password: SecretStr = SecretStr("")
    data_dir: Path = Path("data")
    database_url: str = "postgresql://grifo:grifo@127.0.0.1:5440/grifo"
    # Small model for a busy CPU; on a GPU machine use BAAI/bge-m3.
    embedding_model: str = "intfloat/multilingual-e5-small"
    embedding_device: str = "auto"  # auto picks cuda when there is a GPU
    embedding_threads: int = 8  # 0 = torch default (all cores); fewer is faster on a shared CPU
    embedding_batch: int = 16
    gemini_api_key: SecretStr = SecretStr("")
    judge_model: str = "gemini-3.5-flash-lite"
    contextualizer_model: str = "gemini-3.5-flash-lite"
    llm_daily_token_limit: int = 2_000_000  # input + output tokens per day; 0 = no limit
