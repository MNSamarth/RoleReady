import logging
import time
from typing import List, Any
from langchain_ollama import OllamaEmbeddings

logger = logging.getLogger(__name__)

# Configuration
EMBEDDING_MODEL = "nomic-embed-text"
RETRY_ATTEMPTS = 3
RETRY_BACKOFF = 1.0

# Initialize embedding client
embeddings_model = OllamaEmbeddings(model=EMBEDDING_MODEL)

def get_embedding_client():
    return embeddings_model


def chunked(iterable: Any, size: int):
    """Yield successive n-sized chunks from iterable."""
    for i in range(0, len(iterable), size):
        yield iterable[i:i + size]

def embed_batch_with_retries(texts: List[str]) -> List[List[float]]:
    """
    Embed a batch of texts with retry logic.
    """
    client = get_embedding_client()
    last_exc = None
    
    for attempt in range(1, RETRY_ATTEMPTS + 1):
        try:
            if hasattr(client, "embed_documents"):
                return client.embed_documents(texts)
            else:
                return [client.embed_query(t) for t in texts]
        except Exception as e:
            last_exc = e
            sleep_for = RETRY_BACKOFF * attempt
            logger.warning("[embed] failed attempt %d/%d, retrying in %.1fs: %s", attempt, RETRY_ATTEMPTS, sleep_for, e)
            time.sleep(sleep_for)
            
    if last_exc:
        raise last_exc
    return []
