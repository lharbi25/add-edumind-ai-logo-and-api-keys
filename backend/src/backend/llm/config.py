"""LLM configuration loaded from the central Settings object."""
from backend.config import settings


class LLMConfig:
    """Resolved LLM configuration."""

    def __init__(self):
        self.mode = settings.llm_mode.lower()
        self.zai_api_key = settings.zai_api_key
        self.zai_base_url = settings.zai_base_url
        self.zai_model = settings.zai_model

        # Ollama Local (native API, no API key).
        self.local_base_url = settings.ollama_base_url
        self.local_model = settings.ollama_model
        self.local_timeout_seconds = settings.ollama_timeout_seconds
        self.local_temperature = settings.ollama_temperature
        self.local_context_window = settings.ollama_context_window
        # Aliases matching the local environment variable names.
        self.ollama_base_url = settings.ollama_base_url
        self.ollama_model = settings.ollama_model
        self.ollama_local_base_url = settings.ollama_base_url
        self.ollama_local_model = settings.ollama_model

        # Ollama Cloud aliases matching the environment variable names.
        self.ollama_cloud_api_key = settings.ollama_cloud_api_key
        self.ollama_cloud_base_url = settings.ollama_cloud_base_url
        self.ollama_cloud_model = settings.ollama_cloud_model

    def is_offline(self) -> bool:
        return self.mode == "offline"

    def is_local(self) -> bool:
        return self.mode == "local"

    def is_zai(self) -> bool:
        return self.mode == "zai"

    def is_ollama(self) -> bool:
        return self.mode == "ollama"

    def model_for(self, mode: str) -> str:
        """Return the configured model identifier of a provider."""
        mode = (mode or "").lower()
        if mode == "zai":
            return self.zai_model
        if mode == "local":
            return self.local_model
        if mode == "ollama":
            return self.ollama_cloud_model
        return "offline"

    @property
    def provider_name(self) -> str:
        return self.mode


llm_config = LLMConfig()
