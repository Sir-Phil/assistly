from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field

class Settings(BaseSettings):
    # App Settings
    env: str = "development"
    debug: bool = True
    
    # Infrastructure Connections
    database_url: str = Field(..., alias="DATABASE_URL")
    redis_host: str = Field("localhost", alias="REDIS_HOST")
    redis_port: int = Field(6379, alias="REDIS_PORT")
    
    # Provider Keys
    openrouter_api_key: str = Field(..., alias="OPENROUTER_API_KEY")
    paystack_secret_key: str = Field(..., alias="PAYSTACK_SECRET_KEY")

    # Tell Pydantic to read from a local .env file automatically
    model_config = SettingsConfigDict(
        env_file=".env", 
        env_file_encoding="utf-8", 
        extra="ignore"
    )

# Instantiate settings across our service framework
settings = Settings()