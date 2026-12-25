"""Reads settings from environment variables, which Docker loads from .env."""

from typing import Literal, Self

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Database
    db_host: str
    db_port: int = 5432
    db_name: str
    db_sslmode: str = "prefer"
    db_app_password: str
    db_agent_password: str
    # The deployed backend does not need these three, so they may be empty.
    db_owner_user: str = ""
    db_owner_password: str = ""
    db_evaluator_password: str = ""

    # Login
    secret_key: str = Field(min_length=32)
    cookie_secure: bool = False

    # LLM. Prices are micro-dollars per 1 million tokens.
    llm_provider: Literal["mock", "real"] = "mock"
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    llm_input_price: int = 0
    llm_output_price: int = 0

    # Limits. Costs are micro-dollars.
    llm_timeout_seconds: int = 30
    llm_max_retries: int = 2
    # Free plans limit this. 0 means no limit.
    llm_requests_per_minute: int = 10
    run_max_llm_calls: int = 6
    run_max_seconds: int = 120
    run_max_cost: int = 50_000
    daily_max_cost: int = 500_000
    daily_max_tokens: int = 500_000
    evaluation_max_cost: int = 2_000_000
    demo_max_per_hour: int = 20

    @model_validator(mode="after")
    def real_llm_needs_details(self) -> Self:
        if self.llm_provider == "real":
            if not (self.llm_base_url and self.llm_api_key and self.llm_model):
                raise ValueError(
                    "LLM_PROVIDER=real needs LLM_BASE_URL, LLM_API_KEY and LLM_MODEL"
                )
        return self


# If a setting is missing, the program stops here with a clear error.
settings = Settings()  # pyright: ignore[reportCallIssue]
