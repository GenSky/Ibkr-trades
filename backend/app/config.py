"""Application settings. Secrets live only in the backend .env — never the frontend."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "sqlite:///./data/journal.sqlite"
    calendar_timezone: str = "America/Los_Angeles"
    # Timezone IBKR report timestamps are expressed in when the row itself doesn't say.
    ibkr_report_timezone: str = "America/New_York"

    # Optional Flex Web Service sync — disabled unless explicitly enabled AND a token exists.
    ibkr_flex_sync_enabled: bool = False
    ibkr_flex_token: str = ""
    ibkr_activity_query_id: str = ""
    ibkr_trade_query_id: str = ""
    ibkr_sync_hour: int = 6

    upload_dir: str = "./uploads"

    @property
    def flex_sync_available(self) -> bool:
        return bool(self.ibkr_flex_sync_enabled and self.ibkr_flex_token)


@lru_cache
def get_settings() -> Settings:
    return Settings()
