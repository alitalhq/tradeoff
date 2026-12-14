from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://tradeoff:tradeoff@localhost:55432/tradeoff"
    app_env: Literal["dev", "test", "prod"] = "prod"
    credential_key: str = ""
    migrations_dir: str = ""
    # None means "on everywhere except tests"; set explicitly to override.
    replay_runner_enabled: bool | None = None
    # Alpaca market data (prices, Benzinga news, corporate actions) and the asset list.
    alpaca_api_key_id: str = ""
    alpaca_api_secret_key: str = ""
    alpaca_data_url: str = "https://data.alpaca.markets"
    alpaca_trading_url: str = "https://paper-api.alpaca.markets"
    alpaca_stream_url: str = "wss://stream.data.alpaca.markets"
    # "iex" works on every Alpaca account; "sip" needs a market data subscription for recent data.
    alpaca_feed: str = "iex"

    # Binance public market data for the crypto main accounts; None means on except in tests.
    crypto_feed_enabled: bool | None = None
    binance_stream_url: str = "wss://data-stream.binance.vision"
    binance_rest_url: str = "https://data-api.binance.vision"

    @property
    def crypto_enabled(self) -> bool:
        if self.crypto_feed_enabled is not None:
            return self.crypto_feed_enabled
        return self.app_env != "test"

    @property
    def alpaca_configured(self) -> bool:
        return bool(self.alpaca_api_key_id and self.alpaca_api_secret_key)

    @property
    def runner_enabled(self) -> bool:
        if self.replay_runner_enabled is not None:
            return self.replay_runner_enabled
        return self.app_env != "test"


@lru_cache
def get_settings() -> Settings:
    return Settings()
