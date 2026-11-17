from pydantic import Field, model_validator
from pydantic_settings import BaseSettings

DEV_SECRET_KEY = "dev-only-secret-key-change-me-in-production-0000"


class Settings(BaseSettings):
    """All configuration comes from environment variables (see /.env.example)."""

    environment: str = "development"
    database_url: str

    # Signs access tokens and email links. Rotating it logs everyone out.
    secret_key: str = Field(min_length=32)
    # Public URL of the web app: used in email links, the CSRF origin check, and
    # to decide whether cookies get the Secure flag (https only).
    app_url: str = "http://localhost:3000"
    # Extra browser origins allowed to call the API (comma separated). Empty for the
    # default single-origin deploy.
    cors_origins: str = ""

    smtp_host: str = "mailpit"
    smtp_port: int = 1025
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_starttls: bool = False
    email_from: str = "LaunchKit <no-reply@localhost>"

    # Stripe. Leave empty to run without billing: the billing endpoints then answer
    # 503 billing_not_configured and everything else works.
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_price_id_pro: str = ""

    # Per client IP, on register, login, resend, forgot and reset. Format: "10/minute".
    auth_rate_limit: str = "10/minute"
    # shortcut: in-memory counters are per worker process, set redis://host:6379
    # before running more than one worker.
    rate_limit_storage_uri: str = "memory://"

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def cookie_secure(self) -> bool:
        return self.app_url.startswith("https://")

    @property
    def allowed_origins(self) -> list[str]:
        extra = [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]
        return [self.app_url.rstrip("/"), *extra]

    @model_validator(mode="after")
    def _refuse_unsafe_production_settings(self):
        """Fail at startup rather than run insecurely."""
        if self.is_production and self.secret_key == DEV_SECRET_KEY:
            raise ValueError("SECRET_KEY is still the development default")
        if self.is_production and not self.cookie_secure:
            # Over http the session cookies would lack the Secure flag.
            raise ValueError("APP_URL must start with https:// in production")
        return self


settings = Settings()
