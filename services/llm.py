# services/llm.py
# LLM client factories and the LangChain wrapper for DeepSeek via
# the Azure AI Inference SDK.

from __future__ import annotations

from typing import Any, List, Optional

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.messages import SystemMessage as LCSystemMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from .constants import (
    DEEPSEEK_MODEL,
    EMBEDDING_MODEL,
    GITHUB_MODELS_ENDPOINT,
    GPT5_MODEL,
)


class DeepSeekGitHubModel(BaseChatModel):
    """LangChain-compatible chat model backed by the Azure AI Inference SDK.

    Uses Microsoft's azure-ai-inference package to call DeepSeek-V3-0324
    through the GitHub Models endpoint.
    """

    endpoint: str = GITHUB_MODELS_ENDPOINT
    github_token: str
    model_name: str = DEEPSEEK_MODEL
    temperature: float = 0.1
    max_tokens: int = 3000

    @property
    def _llm_type(self) -> str:
        return "deepseek-azure-ai-inference"

    def _generate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[Any] = None,
        **kwargs: Any,
    ) -> ChatResult:
        from azure.ai.inference import ChatCompletionsClient  # type: ignore
        from azure.ai.inference.models import (  # type: ignore
            AssistantMessage as AzureAssistantMessage,
            SystemMessage as AzureSystemMessage,
            UserMessage as AzureUserMessage,
        )
        from azure.core.credentials import AzureKeyCredential  # type: ignore

        client = ChatCompletionsClient(
            endpoint=self.endpoint,
            credential=AzureKeyCredential(self.github_token),
        )

        azure_messages: list = []
        for msg in messages:
            if isinstance(msg, LCSystemMessage):
                azure_messages.append(AzureSystemMessage(content=str(msg.content)))
            elif isinstance(msg, HumanMessage):
                azure_messages.append(AzureUserMessage(content=str(msg.content)))
            elif isinstance(msg, AIMessage):
                azure_messages.append(AzureAssistantMessage(content=str(msg.content)))

        response = client.complete(
            model=self.model_name,
            messages=azure_messages,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
        )

        content: str = response.choices[0].message.content or ""
        return ChatResult(
            generations=[ChatGeneration(message=AIMessage(content=content))]
        )


def get_embeddings(github_token: str) -> OpenAIEmbeddings:
    """Return an OpenAI embeddings client pointed at the GitHub Models endpoint."""
    return OpenAIEmbeddings(
        model=EMBEDDING_MODEL,
        base_url=GITHUB_MODELS_ENDPOINT,
        api_key=github_token,
    )


def get_llm(model_choice: str, github_token: str) -> BaseChatModel:
    """Return the correct LLM instance for the chosen model.

    GPT-5      → OpenAI SDK (langchain_openai.ChatOpenAI)
    DeepSeek   → Azure AI Inference SDK (DeepSeekGitHubModel wrapper)
    """
    if model_choice == "OpenAI GPT-5":
        return ChatOpenAI(
            model=GPT5_MODEL,
            api_key=github_token,
            base_url=GITHUB_MODELS_ENDPOINT,
            temperature=0.1,
            max_tokens=3000,
        )
    if model_choice == "DeepSeek-V3-0324":
        return DeepSeekGitHubModel(
            github_token=github_token,
            endpoint=GITHUB_MODELS_ENDPOINT,
            model_name=DEEPSEEK_MODEL,
            temperature=0.1,
            max_tokens=3000,
        )
    raise ValueError(f"Unknown model choice: {model_choice!r}")


def validate_github_token(github_token: str) -> bool:
    """Return True if the token can reach the GitHub Models embeddings endpoint.

    Makes the cheapest possible API call (single-token embedding) so we confirm
    both authentication and Models scope without spending significant quota.
    """
    from openai import AuthenticationError, OpenAI  # type: ignore

    try:
        client = OpenAI(base_url=GITHUB_MODELS_ENDPOINT, api_key=github_token)
        client.embeddings.create(model=EMBEDDING_MODEL, input="ok")
        return True
    except AuthenticationError:
        return False
    except Exception:
        return False
