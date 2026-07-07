"""외부 API 클라이언트: Cohere(임베딩·리랭크), OpenRouter(챗), Supabase.

- Cohere·OpenRouter는 requests로 REST 직접 호출
- 429/5xx 지수 백오프 재시도
"""
import time

import requests

from . import config


def _post_with_retry(url: str, headers: dict, payload: dict,
                     max_retries: int = 5, timeout: int = 120) -> dict:
    """POST + 429/5xx 지수 백오프 재시도."""
    backoff = 2.0
    last_err = None
    for attempt in range(max_retries):
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
        except requests.RequestException as e:
            last_err = e
            time.sleep(backoff)
            backoff *= 2
            continue
        if resp.status_code == 429 or resp.status_code >= 500:
            last_err = RuntimeError(f"HTTP {resp.status_code}: {resp.text[:300]}")
            time.sleep(backoff)
            backoff *= 2
            continue
        resp.raise_for_status()
        return resp.json()
    raise RuntimeError(f"{url} 호출 실패 (재시도 {max_retries}회 소진): {last_err}")


# ---------------------------------------------------------------- Cohere

def cohere_embed(texts: list[str], input_type: str) -> list[list[float]]:
    """Cohere embed-multilingual-v3.0 임베딩.

    input_type: 'search_document'(적재) | 'search_query'(질의)
    96개 배치 제한을 준수해 분할 호출.
    """
    headers = {
        "Authorization": f"Bearer {config.COHERE_API_KEY}",
        "Content-Type": "application/json",
    }
    embeddings: list[list[float]] = []
    for i in range(0, len(texts), config.EMBED_BATCH_SIZE):
        batch = texts[i:i + config.EMBED_BATCH_SIZE]
        data = _post_with_retry(config.COHERE_EMBED_URL, headers, {
            "model": config.EMBED_MODEL,
            "texts": batch,
            "input_type": input_type,
            "embedding_types": ["float"],
        })
        embeddings.extend(data["embeddings"]["float"])
    return embeddings


def cohere_rerank(query: str, documents: list[str], top_n: int) -> list[dict]:
    """Cohere rerank-v3.5. [{index, relevance_score}, ...] 반환 (관련도 내림차순)."""
    headers = {
        "Authorization": f"Bearer {config.COHERE_API_KEY}",
        "Content-Type": "application/json",
    }
    data = _post_with_retry(config.COHERE_RERANK_URL, headers, {
        "model": config.RERANK_MODEL,
        "query": query,
        "documents": documents,
        "top_n": top_n,
    })
    return data["results"]


# ------------------------------------------------------------ OpenRouter

def openrouter_chat(messages: list[dict], temperature: float = 0.0) -> str:
    """OpenRouter 챗 완성. 모델은 env OPENROUTER_MODEL."""
    headers = {
        "Authorization": f"Bearer {config.OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
    }
    data = _post_with_retry(config.OPENROUTER_CHAT_URL, headers, {
        "model": config.OPENROUTER_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": config.MAX_TOKENS,
    })
    return data["choices"][0]["message"]["content"]


# -------------------------------------------------------------- Supabase

_supabase_client = None


def get_supabase():
    """Supabase 클라이언트 (지연 생성, 싱글턴)."""
    global _supabase_client
    if _supabase_client is None:
        from supabase import create_client
        _supabase_client = create_client(
            config.SUPABASE_URL, config.SUPABASE_SERVICE_KEY
        )
    return _supabase_client
