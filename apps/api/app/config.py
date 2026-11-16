from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """All configuration comes from environment variables (see /.env.example)."""

    environment: str = "development"
    database_url: str

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


settings = Settings()
