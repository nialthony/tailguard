from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[2]
ENV_FILE = ROOT_DIR / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # CoinGecko Analyst / Pro API
    coingecko_api_key: str = ""
    coingecko_api_base_url: str = "https://pro-api.coingecko.com/api/v3"
    coingecko_mcp_url: str = "https://mcp.api.coingecko.com/mcp"

    # Gemini
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash"

    # Solana
    solana_cluster: str = "devnet"
    solana_rpc_url: str = "https://api.devnet.solana.com"
    solana_mainnet_rpc_url: str = "https://api.mainnet-beta.solana.com"
    jupiter_api_base_url: str = "https://lite-api.jup.ag/swap/v1"
    tailguard_policy_program_id: str = ""

    # x402
    x402_enabled: bool = True
    x402_receiver_wallet: str = ""
    x402_price_usdc: float = 0.01

    # Telegram
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    # Server
    backend_host: str = "0.0.0.0"
    backend_port: int = 8000
    cors_origins: str = "http://localhost:3000"
    policy_admin_token: str = ""

    @property
    def is_pro_api(self) -> bool:
        return "pro-api.coingecko.com" in self.coingecko_api_base_url

    @property
    def coingecko_headers(self) -> dict[str, str]:
        header_name = "x-cg-pro-api-key" if self.is_pro_api else "x-cg-demo-api-key"
        return {
            header_name: self.coingecko_api_key,
            "Accept": "application/json",
        }


settings = Settings()

