# services/constants.py
# Shared constants for the RAG pipeline.

GITHUB_MODELS_ENDPOINT = "https://models.inference.ai.azure.com"
EMBEDDING_MODEL = "text-embedding-3-small"
GPT5_MODEL = "gpt-5"
DEEPSEEK_MODEL = "DeepSeek-V3-0324"
COLLECTION_NAME = "rag_documents"

MODEL_CHOICES: dict[str, str] = {
    "OpenAI GPT-5": GPT5_MODEL,
    "DeepSeek-V3-0324": DEEPSEEK_MODEL,
}
