from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="PELADEX_", extra="ignore")

    database_url: str = "sqlite:///./peladex.db"

    session_cookie_name: str = "peladex_session"
    session_ttl_days: int = 30
    cookie_secure: bool = False
    cookie_samesite: str = "lax"

    allow_registration: bool = True

    public_url: str = "http://localhost:5173"
    oauth_redirect_uris: str = (
        "https://claude.ai/api/mcp/auth_callback,"
        "https://claude.com/api/mcp/auth_callback,"
        "https://chatgpt.com/connector_platform_oauth_redirect,"
        "https://chatgpt.com/connector/oauth/*"
    )

    rate_limit_enabled: bool = True
    rate_limit_login: str = "5/minute"
    rate_limit_register: str = "3/minute"
    rate_limit_public: str = "30/minute"
    rate_limit_photo: str = "300/minute"
    rate_limit_import: str = "20/minute"
    rate_limit_mcp_public_group: str = "60/minute"
    rate_limit_mcp_public_total: str = "300/minute"
    rate_limit_mcp_account: str = "60/minute"
    rate_limit_oauth_register: str = "30/hour"
    rate_limit_oauth_authorize: str = "20/minute"


settings = Settings()
