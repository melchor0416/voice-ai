from pathlib import Path

from dotenv import load_dotenv
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_ENV_FILE = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(_ENV_FILE)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    app_env: str = "development"
    log_level: str = "INFO"

    database_url: str = "postgresql+asyncpg://postgres:postgres@127.0.0.1:54322/postgres"
    redis_url: str = "redis://127.0.0.1:6379"

    supabase_url: str = "http://127.0.0.1:54321"
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""

    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_phone_number: str = ""

    deepgram_api_key: str = ""
    deepgram_model: str = "nova-2"
    anthropic_api_key: str = ""
    cartesia_api_key: str = ""
    cartesia_model_id: str = "sonic-3.5"
    cartesia_voice_id: str = ""
    elevenlabs_api_key: str = ""

    llm_realtime_model: str = "claude-haiku-4-5-20251001"
    public_base_url: str = "http://127.0.0.1:8000"
    dev_sms_mock: bool = True
    # Comma-separated browser origins allowed for dashboard API (CORS).
    cors_origins: str = (
        "http://127.0.0.1:3000,http://localhost:3000,https://voice-ao.vercel.app"
    )

    # Conversation / cost controls
    max_call_history_turns: int = 8  # LLM context window (user+assistant pairs)
    db_echo: bool = False  # verbose SQL logging — keep off in prod

    # Voice smoothness
    # Silence (ms) Deepgram waits before declaring the caller's turn over. Higher
    # = more tolerant of mid-thought pauses (e.g. recalling a date of birth) at
    # the cost of slower responses. Deepgram rejects the handshake (HTTP 400) for
    # values below 1000ms.
    deepgram_utterance_end_ms: int = 1500
    deepgram_endpointing_ms: int = 600
    thinking_filler: str = ""  # empty disables the "let me check" filler
    thinking_filler_after_ms: int = 1000  # only play filler if reply is slower than this
    barge_in_min_words: int = 2  # ignore shorter backchannels while speaking

    # Cost model (USD) — from architecture spec
    cost_twilio_inbound_per_min: float = 0.0085
    cost_twilio_outbound_per_min: float = 0.005
    cost_stt_per_min: float = 0.0043
    cost_llm_per_call: float = 0.00025
    cost_tts_per_char: float = 0.000015

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        """Railway/Supabase often provide postgresql:// — async SQLAlchemy needs +asyncpg."""
        if isinstance(value, str) and value.startswith("postgresql://"):
            return value.replace("postgresql://", "postgresql+asyncpg://", 1)
        return value


settings = Settings()


def cors_allowed_origins() -> list[str]:
    return [origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()]


def streaming_voice_enabled() -> bool:
    """Use Twilio Media Streams + Deepgram + Cartesia when both voice keys are set."""
    return bool(settings.deepgram_api_key and settings.cartesia_api_key)
