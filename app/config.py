"""应用配置。"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """从环境变量读取的应用配置。"""

    app_secret: str = ""
    passcode: str = ""
    tz: str = "Asia/Shanghai"
    ollama_url: str = "http://host.docker.internal:11434/v1"
    vision_model: str = "qwen3-vl:4b-instruct"
    daily_kcal: int = 2100
    protein_g: int = 130

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
