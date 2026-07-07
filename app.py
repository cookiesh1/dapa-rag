"""Streamlit UI — Naive vs Advanced RAG 나란히 비교.

실행: streamlit run app.py   (.env 필요, st.secrets 미사용)
"""
import streamlit as st

from src import config
from src.rag import RagAnswer, run_rag

st.set_page_config(page_title="방위사업청 훈령 RAG", page_icon="📜", layout="wide")

st.title("방위사업청 훈령 RAG — Naive vs Advanced 비교")
st.caption(
    "「국방전력발전업무훈령」·「방위사업관리규정」 발췌 10건 기반. "
    "제공된 조문만 근거로 답하며, 근거가 없으면 답을 거부합니다."
)

missing = [k for k, v in config.REQUIRED_KEYS.items() if not v]
if missing:
    st.error(f".env에 필수 키가 없습니다: {', '.join(missing)}")
    st.stop()

question = st.text_input(
    "질문",
    placeholder="예: 무기체계 소요를 제기할 수 있는 기관은 어디인가요?",
)
run = st.button("질의 실행", type="primary")


def render_result(r: RagAnswer) -> None:
    st.metric("소요시간", f"{r.latency_ms:,} ms")
    if r.abstain:
        st.warning(r.answer)
    else:
        st.markdown(r.answer)
        if r.citations:
            st.markdown("**인용:** " + ", ".join(f"`{c}`" for c in r.citations))
    if r.expanded_queries:
        with st.expander(f"확장 질의 ({len(r.expanded_queries)}개)"):
            for q in r.expanded_queries:
                st.markdown(f"- {q}")
    st.markdown("**근거 조문**")
    for i, c in enumerate(r.retrieved, 1):
        scores = f"유사도 {c['similarity']:.4f}"
        if "rerank_score" in c:
            scores += f" · rerank {c['rerank_score']:.4f}"
        label = f"{i}. {c['article_no']}({c['article_title']}) — {scores}"
        with st.expander(label):
            st.caption(f"{c['doc_title']} ({c['doc_id']})")
            st.text(c["content"])


if run and question.strip():
    col_naive, col_adv = st.columns(2)
    with col_naive:
        st.subheader("Naive RAG")
        st.caption("질문 임베딩 → top-5 → 답변")
        with st.spinner("Naive RAG 실행 중..."):
            naive = run_rag(question.strip(), "naive")
        render_result(naive)
    with col_adv:
        st.subheader("Advanced RAG")
        st.caption("질의확장(멀티쿼리+HyDE) → top-8×5 → Rerank top-5 → 답변")
        with st.spinner("Advanced RAG 실행 중..."):
            adv = run_rag(question.strip(), "advanced")
        render_result(adv)
