from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_env: str = "development"
    vector_backend: str = "chroma"
    chroma_path: str = ".data/chroma"
    postgres_dsn: str = "postgresql+psycopg://copilot:copilot@localhost:5432/copilot"
    pii_provider: str = "local"
    google_cloud_project: str | None = None
    google_cloud_location: str = "us-central1"
    gemini_api_key: str | None = None
    google_genai_use_vertexai: bool = False
    gemini_model: str = "gemini-2.5-flash"
    bigquery_dataset: str = "okf_copilot"
    bigquery_table: str = "policy_audit_records"
    # Silo connectors — optional, leave blank to skip
    drive_folder_id: str | None = None
    api_connector_url: str | None = None
    api_connector_token: str | None = None


settings = Settings()
