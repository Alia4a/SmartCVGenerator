from pydantic_settings import BaseSettings
from pydantic import field_validator
from typing import List


class Settings(BaseSettings):
    APP_NAME: str = "SmartCV"
    DEBUG: bool = True

    # JWT — must be set in .env; no default to prevent insecure fallback
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440  # 24 hours

    # Groq (Llama 3.3 70B) — 14,400 free req/day
    GROQ_API_KEY: str = ""

    # Serper.dev — used for Google Jobs search. Free: 2,500 req/month.
    SERPER_KEY: str = ""

    # Coursera RapidAPI — Collection For Coursera Courses
    COURSERA_API_KEY: str = ""

    # Database
    DATABASE_URL: str = "sqlite:///./smartcv.db"

    # CORS
    ALLOWED_ORIGINS: str = "http://localhost:3000,http://localhost:5173,http://127.0.0.1:5500"

    @property
    def origins_list(self) -> List[str]:
        raw = self.ALLOWED_ORIGINS.strip()
        if raw == "*":
            return ["*"]
        return [o.strip() for o in raw.split(",")]

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
