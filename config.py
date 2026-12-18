

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

load_dotenv(dotenv_path=".env", override=True)

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    APP_NAME: str = " Snowflake Data Analytics Platform"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = True

    SNOWFLAKE_USER: str = ".."
    SNOWFLAKE_PASSWORD: str = ".."
    SNOWFLAKE_ACCOUNT: str = ".."
    SNOWFLAKE_WAREHOUSE: str = ".."
    SNOWFLAKE_DATABASE: str = "ECOMMERCE_DATA"
    SNOWFLAKE_SCHEMA: str = "PUBLIC"
    SNOWFLAKE_ROLE: str = "ACCOUNTADMIN"
    SNOWFLAKE_STATEMENT_TIMEOUT: int = 60

    GOOGLE_API_KEY: str = "..."  

settings = Settings()