from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        protected_namespaces=("settings_",),
    )

    # App
    app_name: str = "Business Analysis Platform"
    app_version: str = "1.0.0"
    debug: bool = False
    cors_origins: list[str] = ["http://localhost:8501"]

    # OpenAI / OpenRouter
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"

    # Redis
    redis_url: str = "redis://localhost:6379/0"
    redis_stream_db: int = 1

    # ChromaDB
    chroma_host: str = "localhost"
    chroma_port: int = 8001
    chroma_persist_dir: str = "./chroma_data"

    # Celery
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/0"
    celery_task_soft_time_limit: int = 600
    celery_task_time_limit: int = 720

    # Models
    model_large: str = "gpt-4o"
    model_medium: str = "gpt-4o-mini"
    model_small: str = "gpt-4o-mini"

    # Workflow constraints
    max_critic_iterations: int = 3
    critic_quality_threshold: float = 7.0
    max_workflow_tokens: int = 100_000
    workflow_timeout_seconds: int = 600
    max_prompt_length: int = 10_000
    max_output_tokens_large: int = 4096
    max_output_tokens_medium: int = 2048
    max_output_tokens_small: int = 1024
    max_cost_per_workflow: float = 2.0


settings = Settings()
