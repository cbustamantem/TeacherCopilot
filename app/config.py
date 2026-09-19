from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / '.env', extra='ignore')
    public_base_url: str = ''
    ambiguous_api_key: str = ''
    openai_api_key: str = ''
    openai_transcription_model: str = 'gpt-4o-mini-transcribe'
    openai_analysis_model: str = 'gpt-4o-mini'
    audio_chunk_seconds: int = Field(default=5, ge=5, le=30)
    analysis_interval_seconds: int = Field(default=60, ge=10, le=600)
