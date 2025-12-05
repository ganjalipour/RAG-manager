from abc import ABC, abstractmethod

from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI

from utils import get_conf


class LLMModel(ABC):
    """Abstract base class for language models."""

    @abstractmethod
    def get_model(self, **kwargs) -> BaseChatModel:
        """Gets the chat model object.

        Returns:
            object: The chat model object.
        """
        pass


class OpenAIModel(LLMModel):
    """Concrete implementation of LLMModel for OpenAI models."""

    def __init__(self):
        """Initializes the OpenAIModel params."""
        self.model = get_conf("OPENAI_MODEL_NAME")
        self.temperature = float(get_conf("TEMPERATURE"))
        self.openai_api_key = get_conf("OPENAI_API_KEY")
        self.max_tokens = int(get_conf("MAX_TOKENS"))

    def get_model(self, **kwargs):
        """Gets the chat model object, using defaults from self if not in kwargs.

        Returns:
            ChatOpenAI: The chat model object.
        """
        defaults = {
            "model": self.model,
            "temperature": self.temperature,
            "openai_api_key": self.openai_api_key,
            "max_tokens": self.max_tokens,
        }
        # Merge the default values with kwargs (kwargs take precedence)
        # This way, if kwargs contains the key, it will override the default from self
        combined_params = {**defaults, **kwargs}

        return ChatOpenAI(**combined_params)


class LLMFactory:
    """Factory class for creating language model instances."""

    @staticmethod
    def create_model():
        """Creates and returns a language model instance based on configuration.

        Returns:
            LLMModel: The language model instance.

        Raises:
            ValueError: If the model name is unsupported.
        """
        model_name = get_conf("LLM_FAMILY_NAME")

        if model_name == "OpenAI":
            return OpenAIModel()
        else:
            if model_name is None:
                raise ValueError(
                    f"Please set LLM_FAMILY_NAME value in .env file. example: LLM_FAMILY_NAME=OpenAI"
                )
            raise ValueError(f"Unsupported model name: {model_name}")
