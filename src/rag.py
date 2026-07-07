"""Naive RAG / Advanced RAG 파이프라인.

- Naive : 질문 임베딩 → pgvector top-5 → 답변
- Advanced : LLM 질의확장(멀티쿼리 3 + HyDE 1) → 5개 질의 각 top-8 검색
             → 중복제거(최고 유사도 유지) → Cohere Rerank top-5 → 답변
"""
import json
import re
import time
from dataclasses import dataclass, field, asdict

from . import config
from .clients import cohere_embed, cohere_rerank, openrouter_chat, get_supabase

SYSTEM_PROMPT = """당신은 방위사업청 훈령 전문 어시스턴트입니다. 다음 규칙을 반드시 지키세요.

1. 아래 제공된 조문만 근거로 답합니다. 조문에 없는 내용은 절대 추측하지 않습니다.
2. 답변 끝에 반드시 근거를 표기합니다. 형식: 근거: [훈령명 제N조]
   (예: 근거: [국방전력발전업무훈령 제12조], [방위사업관리규정 제27조])
3. 제공된 조문에서 답의 근거를 찾을 수 없으면 정확히 "규정에서 찾을 수 없습니다"라고만 답합니다.
"""

ABSTAIN_PHRASE = "규정에서 찾을 수 없습니다"

EXPAND_PROMPT = """다음 질문에 대해 방위사업청 훈령 검색용 질의 확장을 수행하세요.

질문: {question}

아래 JSON 형식으로만 답하세요(다른 텍스트 금지):
{{
  "queries": ["재표현 질의 1", "재표현 질의 2", "재표현 질의 3"],
  "hyde": "이 질문에 답할 법한 가상의 훈령 조문 1개(제N조(제목) ① ... 형식, 3~5문장)"
}}"""


@dataclass
class RagAnswer:
    answer: str
    citations: list = field(default_factory=list)
    abstain: bool = False
    mode: str = "naive"
    latency_ms: int = 0
    retrieved: list = field(default_factory=list)  # 근거 청크(점수 포함)
    expanded_queries: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------- 검색

def search_chunks(query_embedding: list[float], match_count: int,
                  filter_doc_id: str | None = None) -> list[dict]:
    """dapa_match_chunks RPC 호출. [{id, doc_id, ..., similarity}, ...]"""
    res = get_supabase().rpc(config.RPC_MATCH, {
        "query_embedding": query_embedding,
        "match_count": match_count,
        "filter_doc_id": filter_doc_id,
    }).execute()
    return res.data or []


# ---------------------------------------------------------------- 공통

def _build_context(chunks: list[dict]) -> str:
    blocks = []
    for i, c in enumerate(chunks, 1):
        blocks.append(f"[조문 {i}]\n{c['content']}")
    return "\n\n".join(blocks)


def _extract_citations(answer: str) -> list[str]:
    """답변의 '근거: [...]' 표기에서 인용 목록 추출."""
    tail = answer[answer.rfind("근거"):] if "근거" in answer else answer
    return re.findall(r"\[([^\[\]]+)\]", tail)


def _generate_answer(question: str, chunks: list[dict], mode: str) -> RagAnswer:
    context = _build_context(chunks)
    user_msg = f"다음 조문을 근거로 질문에 답하세요.\n\n{context}\n\n질문: {question}"
    answer = openrouter_chat([
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_msg},
    ])
    abstain = ABSTAIN_PHRASE in answer
    citations = [] if abstain else _extract_citations(answer)
    return RagAnswer(answer=answer, citations=citations, abstain=abstain,
                     mode=mode, retrieved=chunks)


# ---------------------------------------------------------------- Naive

def naive_rag(question: str) -> RagAnswer:
    t0 = time.time()
    q_emb = cohere_embed([question], input_type="search_query")[0]
    chunks = search_chunks(q_emb, config.TOP_K_NAIVE)
    result = _generate_answer(question, chunks, mode="naive")
    result.latency_ms = int((time.time() - t0) * 1000)
    return result


# -------------------------------------------------------------- Advanced

def expand_queries(question: str) -> tuple[list[str], list[str]]:
    """LLM 질의 확장. (전체 질의 리스트[원질문 포함 5개], 확장분만) 반환.

    파싱 실패 시 원 질문 1개로 폴백.
    """
    try:
        raw = openrouter_chat([
            {"role": "user", "content": EXPAND_PROMPT.format(question=question)},
        ])
        raw = re.sub(r"^```(json)?|```$", "", raw.strip(), flags=re.MULTILINE).strip()
        data = json.loads(raw)
        multi = [q for q in data.get("queries", []) if isinstance(q, str)][:config.NUM_MULTI_QUERIES]
        hyde = data.get("hyde", "")
        expanded = multi + ([hyde] if hyde else [])
    except (json.JSONDecodeError, KeyError, TypeError, RuntimeError):
        expanded = []
    return [question] + expanded, expanded


def advanced_rag(question: str) -> RagAnswer:
    t0 = time.time()
    # ① 질의 확장 (원 질문 + 멀티쿼리 3 + HyDE 1 = 5개)
    all_queries, expanded = expand_queries(question)
    # ② 질의별 top-8 검색 → id 중복제거(최고 유사도 유지)
    embeddings = cohere_embed(all_queries, input_type="search_query")
    pool: dict[int, dict] = {}
    for emb in embeddings:
        for c in search_chunks(emb, config.TOP_K_PER_QUERY):
            cid = c["id"]
            if cid not in pool or c["similarity"] > pool[cid]["similarity"]:
                pool[cid] = c
    candidates = sorted(pool.values(), key=lambda c: c["similarity"], reverse=True)
    # ③ Cohere Rerank top-5
    if candidates:
        ranked = cohere_rerank(question, [c["content"] for c in candidates],
                               top_n=min(config.RERANK_TOP_N, len(candidates)))
        top_chunks = []
        for r in ranked:
            c = dict(candidates[r["index"]])
            c["rerank_score"] = r["relevance_score"]
            top_chunks.append(c)
    else:
        top_chunks = []
    # ④ 답변 생성
    result = _generate_answer(question, top_chunks, mode="advanced")
    result.expanded_queries = expanded
    result.latency_ms = int((time.time() - t0) * 1000)
    return result


def run_rag(question: str, mode: str) -> RagAnswer:
    if mode == "naive":
        return naive_rag(question)
    if mode == "advanced":
        return advanced_rag(question)
    raise ValueError(f"알 수 없는 mode: {mode}")
