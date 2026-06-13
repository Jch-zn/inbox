from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    inbox_host: str = "127.0.0.1"
    inbox_port: int = 8000
    inbox_base_url: str = "http://localhost:8000"
    inbox_secret_key: str = "dev-secret-please-change-me"
    inbox_db_path: str = "./dev.db"
    inbox_upload_dir: str = "./uploads"
    inbox_site_password: str = "inbox-dev-password"

    # M4 LLM (placeholders, unused in M1)
    minimax_api_key: str = ""
    minimax_base_url: str = "https://api.minimaxi.com/anthropic/v1"
    minimax_model: str = "MiniMax-M3"

    # M3b: Feishu bot webhook
    feishu_app_id: str = ""
    feishu_app_secret: str = ""
    feishu_verify_token: str = ""
    feishu_encrypt_key: str = ""


settings = Settings()
