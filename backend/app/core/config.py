from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    supabase_url: str
    supabase_publishable_key: str
    supabase_secret_key: str
    gemini_api_key: str = ""
    openai_api_key: str = ""
    gemini_embedding_model: str = "gemini-embedding-001"
    gemini_embedding_output_dimensionality: int = 3072
    cors_origins: str = "http://localhost:4200"

    # Cloud Tasks / Worker
    use_cloud_tasks: bool = False
    gcp_project_id: str = ""
    gcp_region: str = "europe-west1"
    cloud_tasks_queue: str = "role-ready-jobs"
    worker_url: str = ""
    cloud_tasks_service_account: str = ""
    
    # Ingestion Sources
    jira_url: str = ""
    jira_email: str = ""
    jira_api_token: str = ""
    confluence_url: str = ""
    confluence_email: str = ""
    confluence_api_token: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",")]

    class Config:
        env_file = ".env"


@lru_cache
def get_settings() -> Settings:
    return Settings()
