"""환경설정 로드 및 상수 정의."""
import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = PROJECT_ROOT / "docs"

load_dotenv(PROJECT_ROOT / ".env")

# 필수 키
SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY", "")
COHERE_API_KEY = os.getenv("COHERE_API_KEY", "")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")

# 선택 키
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "google/gemini-2.5-flash")
MAX_TOKENS = int(os.getenv("MAX_TOKENS", "1500"))  # 응답 상한 (크레딧 잔액 보호)

# 모델·API 상수
EMBED_MODEL = "embed-multilingual-v3.0"
EMBED_DIM = 1024
EMBED_BATCH_SIZE = 96
RERANK_MODEL = "rerank-v3.5"

COHERE_EMBED_URL = "https://api.cohere.com/v2/embed"
COHERE_RERANK_URL = "https://api.cohere.com/v2/rerank"
OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"

# 검색 파라미터
TOP_K_NAIVE = 5            # Naive RAG top-k
TOP_K_PER_QUERY = 8        # Advanced RAG 질의별 top-k
RERANK_TOP_N = 5           # Rerank 후 최종 개수
NUM_MULTI_QUERIES = 3      # 멀티쿼리 생성 개수

# 청킹 파라미터
MAX_CHUNK_CHARS = 1500     # 이 길이 초과 조문은 항 단위 2차 분할

# DB 객체명 (dapa_ 접두어)
TABLE_NAME = "dapa_rag_chunks"
RPC_MATCH = "dapa_match_chunks"
RPC_TRUNCATE = "dapa_truncate_chunks"

REQUIRED_KEYS = {
    "SUPABASE_URL": SUPABASE_URL,
    "SUPABASE_SERVICE_KEY": SUPABASE_SERVICE_KEY,
    "COHERE_API_KEY": COHERE_API_KEY,
    "OPENROUTER_API_KEY": OPENROUTER_API_KEY,
}


def require_env() -> None:
    """필수 환경변수 검증. 누락 시 어떤 키가 없는지 알려주고 종료."""
    missing = [k for k, v in REQUIRED_KEYS.items() if not v]
    if missing:
        raise SystemExit(
            "필수 환경변수 누락: " + ", ".join(missing)
            + "\n.env.example을 복사해 .env를 만들고 키를 채우세요."
        )
