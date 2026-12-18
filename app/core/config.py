from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    PROJECT_NAME: str = "Aegis Mail Router"
    REDIS_URL: str = "redis://localhost:6379/0"
    OPENAI_API_KEY: str = "sk-mock-key"
    OPENAI_MODEL: str = "gpt-4o-mini"
    SLACK_WEBHOOK_URL: str = ""
    MAX_RETRIES: int = 3
    DLQ_REDIS_KEY: str = "aegis:dlq:failed_emails"

    class Config:
        env_file = ".env"


settings = Settings()
