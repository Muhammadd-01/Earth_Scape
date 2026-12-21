"""Application configuration, read from environment variables / backend/.env."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "EarthScape Climate Agency"
    environment: Literal["development", "test", "production"] = "development"

    # MongoDB
    mongo_uri: str = "mongodb://127.0.0.1:27017"
    mongo_db: str = "earthscape"

    # Security
    jwt_secret: str = Field(default="dev-insecure-change-me-please-0123456789abcdef", min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    password_reset_minutes: int = 30
    max_failed_logins: int = 5
    lockout_minutes: int = 15
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    cookie_secure: bool = False  # set true behind HTTPS
    rate_limit_auth_per_minute: int = 20
    rate_limit_default_per_minute: int = 600
    # Largest non-upload request body (JSON, forms). File uploads are limited by max_upload_mb instead.
    max_json_body_kb: int = 2048
    # Interactive API docs (/docs, /redoc, /openapi.json). Defaults to off in production.
    api_docs_enabled: bool | None = None
    # Signed-in browser sessions end after this many minutes without user activity (0 = never).
    session_idle_minutes: int = 30

    # Storage: "hdfs" uses WebHDFS; "local" uses a directory on this machine (reported as such).
    storage_backend: Literal["hdfs", "local"] = "hdfs"
    hdfs_url: str = "http://127.0.0.1:9870"
    hdfs_user: str = "earthscape"
    hdfs_root: str = "/earthscape"
    hdfs_timeout_seconds: float = 30.0
    local_storage_dir: Path = BACKEND_DIR / "var" / "storage"
    staging_dir: Path = BACKEND_DIR / "var" / "staging"
    max_upload_mb: int = 250

    # Hadoop MapReduce. Command used to run the `hadoop` CLI. On Windows with WSL the default
    # wraps it in `wsl -d Ubuntu --exec bash -lc`; on Linux set HADOOP_SHELL_PREFIX="" .
    mapreduce_engine: Literal["auto", "hadoop", "local"] = "auto"
    hadoop_shell_prefix: str = "wsl -d Ubuntu --exec bash -lc"
    # Empty = this project's infra/scripts/env.sh (translated to a /mnt/<drive>/ path under WSL).
    hadoop_env_script: str = ""
    hadoop_streaming_jar: str = "$HADOOP_HOME/share/hadoop/tools/lib/hadoop-streaming-3.4.3.jar"
    hadoop_python: str = "python3"
    yarn_url: str = "http://127.0.0.1:8088"
    path_translation: Literal["wsl", "none"] = "wsl"

    # Kafka
    kafka_enabled: bool = True
    kafka_bootstrap: str = "127.0.0.1:9092"
    kafka_topic: str = "earthscape.sensors.raw"
    kafka_group: str = "earthscape-backend"

    # Background services
    start_background_services: bool = True
    # Horizontal scaling: each instance behind the load balancer gets its own name and reachable URL.
    instance_name: str = ""
    instance_url: str = "http://127.0.0.1:8000"
    cluster_lease_seconds: int = 20
    simulator_autostart: bool = False

    # Backups
    backup_dir: Path = BACKEND_DIR / "var" / "backups"
    backup_encryption_key: str = ""  # Fernet key; when empty, backups are not encrypted
    # Fernet key for restricted datasets at rest; restricted uploads are refused while it is empty.
    data_encryption_key: str = ""
    backup_interval_hours: float = 24.0
    backup_retention: int = 7

    # Mail: no SMTP in development; messages are written to this outbox as .eml files.
    mail_outbox_dir: Path = BACKEND_DIR / "var" / "outbox"
    frontend_url: str = "http://localhost:5173"

    # Seed accounts (development only)
    seed_admin_email: str = "admin@earthscape.local"
    seed_admin_password: str = "EarthScape!Admin2026"
    seed_analyst_email: str = "analyst@earthscape.local"
    seed_analyst_password: str = "EarthScape!Analyst2026"


@lru_cache
def get_settings() -> Settings:
    return Settings()
