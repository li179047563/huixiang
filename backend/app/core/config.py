from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    app_env: str = "dev"
    database_url: str = "postgresql+psycopg://huixiang:huixiang@localhost:5432/huixiang"
    redis_url: str = "redis://localhost:6379/0"
    jwt_secret: str = "change-me"
    wechat_appid: str = ""
    wechat_secret: str = ""
    feature_realtime_voice: bool = False
    feature_realtime_video: bool = False
    class Config:
        env_file = ".env"

settings = Settings()
