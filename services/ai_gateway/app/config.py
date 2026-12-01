from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    erpnext_base_url: str = "http://erpnext-frontend:8080"
    erpnext_api_key: str = ""
    erpnext_api_secret: str = ""

    wecom_corp_id: str = ""
    wecom_agent_id: str = ""
    wecom_agent_secret: str = ""
    wecom_callback_token: str = ""
    wecom_encoding_aes_key: str = ""
    wecom_briefing_chat_id: str = ""

    llm_api_base: str = "https://api.example.com/v1"
    llm_api_key: str = ""
    llm_model_vision: str = "qwen-vl-max"
    llm_model_text: str = "deepseek-chat"

    gateway_redis_url: str = "redis://redis-cache:6379/2"

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
