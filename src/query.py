"""CLI 질의 도구.

사용법:
  python -m src.query "소요제기 기관은 어디인가?" --mode naive|advanced|both
"""
import argparse

from . import config
from .rag import RagAnswer, run_rag


def print_answer(r: RagAnswer) -> None:
    print(f"\n{'=' * 70}")
    print(f"[{r.mode.upper()}]  소요시간: {r.latency_ms}ms  abstain: {r.abstain}")
    print("=" * 70)
    print(r.answer)
    if r.citations:
        print(f"\n인용: {r.citations}")
    if r.expanded_queries:
        print("\n확장 질의:")
        for q in r.expanded_queries:
            print(f"  - {q[:80]}{'...' if len(q) > 80 else ''}")
    print("\n근거 청크:")
    for i, c in enumerate(r.retrieved, 1):
        scores = f"유사도 {c['similarity']:.4f}"
        if "rerank_score" in c:
            scores += f" / rerank {c['rerank_score']:.4f}"
        print(f"  {i}. {c['doc_id']} {c['article_no']}({c['article_title']}) — {scores}")


def main() -> None:
    parser = argparse.ArgumentParser(description="훈령 RAG 질의")
    parser.add_argument("question", help="질문")
    parser.add_argument("--mode", choices=["naive", "advanced", "both"],
                        default="both")
    args = parser.parse_args()
    config.require_env()

    modes = ["naive", "advanced"] if args.mode == "both" else [args.mode]
    results = [run_rag(args.question, m) for m in modes]
    for r in results:
        print_answer(r)

    if len(results) == 2:
        n, a = results
        print(f"\n{'=' * 70}")
        print("[비교 요약]")
        print(f"  naive    : {n.latency_ms:>6}ms, 인용 {len(n.citations)}건, abstain={n.abstain}")
        print(f"  advanced : {a.latency_ms:>6}ms, 인용 {len(a.citations)}건, abstain={a.abstain}")


if __name__ == "__main__":
    main()
