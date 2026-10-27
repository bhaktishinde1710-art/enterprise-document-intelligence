from app.core.config import Settings


def test_settings_initialization():
    """Verify settings defaults and environment variable resolution."""
    settings = Settings()
    assert settings.PROJECT_NAME == "Enterprise Document Intelligence Platform"
    assert settings.API_V1_PREFIX == "/api/v1"
    assert settings.POSTGRES_DB == "document_intelligence"
    assert settings.POSTGRES_PORT == 5432
    assert "postgresql://" in settings.sync_database_url


def test_custom_database_url():
    """Verify that explicitly set DATABASE_URL overrides individual postgres credentials."""
    custom_url = "postgresql://custom_user:custom_pass@dbserver:5433/custom_db"
    settings = Settings(DATABASE_URL=custom_url)
    assert settings.sync_database_url == custom_url
