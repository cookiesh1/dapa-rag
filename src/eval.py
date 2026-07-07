"""평가 하네스.

eval/questions.csv(20건)를 naive/advanced 모드로 실행하고
① 정확성(expected_keyword 포함율) ② Recall@5(expected_article 검색 포함율)
③ abstain 오작동율 을 markdown 표로 출력한다.

사용법: python -m src.eval [--mode naive|advanced|both] [--out eval/results.md]
"""
import argparse
import csv
from pathlib import Path

from . import config
from .rag import RagAnswer, run_rag

QUESTIONS_CSV = config.PROJECT_ROOT / "eval" / "questions.csv"


def load_questions(path: Path = QUESTIONS_CSV) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def evaluate_one(q: dict, result: RagAnswer) -> dict:
    """질문 1건 채점."""
    keyword_hit = (not result.abstain) and (q["expected_keyword"] in result.answer)
    expected_doc_stem = Path(q["expected_doc"]).stem
    recall_hit = any(
        c["article_no"] == q["expected_article"] and c["doc_id"] == expected_doc_stem
        for c in result.retrieved
    )
    return {
        "question": q["question"],
        "expected_article": q["expected_article"],
        "expected_doc": expected_doc_stem,
        "keyword_hit": keyword_hit,
        "recall_hit": recall_hit,
        "abstain": result.abstain,
        "latency_ms": result.latency_ms,
    }


def run_mode(questions: list[dict], mode: str) -> list[dict]:
    rows = []
    for i, q in enumerate(questions, 1):
        print(f"[{mode}] {i}/{len(questions)}: {q['question'][:40]}...")
        result = run_rag(q["question"], mode)
        rows.append(evaluate_one(q, result))
    return rows


def summarize(rows: list[dict]) -> dict:
    n = len(rows)
    return {
        "accuracy": sum(r["keyword_hit"] for r in rows) / n,
        "recall_at_5": sum(r["recall_hit"] for r in rows) / n,
        "abstain_error": sum(r["abstain"] for r in rows) / n,
        "avg_latency_ms": sum(r["latency_ms"] for r in rows) / n,
    }


def render_markdown(results: dict[str, list[dict]]) -> str:
    """eval/results_TEMPLATE.md 형식으로 렌더링."""
    lines = ["# 평가 결과", ""]
    lines.append(f"- 질문 수: {len(next(iter(results.values())))}건")
    lines.append(f"- 챗 모델: {config.OPENROUTER_MODEL}")
    lines.append("")
    lines.append("## 요약")
    lines.append("")
    lines.append("| 모드 | 정확성(keyword 포함) | Recall@5 | abstain 오작동율 | 평균 latency(ms) |")
    lines.append("|------|---------------------|----------|------------------|------------------|")
    for mode, rows in results.items():
        s = summarize(rows)
        lines.append(
            f"| {mode} | {s['accuracy']:.1%} | {s['recall_at_5']:.1%} "
            f"| {s['abstain_error']:.1%} | {s['avg_latency_ms']:.0f} |")
    for mode, rows in results.items():
        lines.append("")
        lines.append(f"## 상세 — {mode}")
        lines.append("")
        lines.append("| # | 질문 | 정답 조문 | keyword | recall@5 | abstain |")
        lines.append("|---|------|-----------|---------|----------|---------|")
        for i, r in enumerate(rows, 1):
            q_short = r["question"][:38] + ("…" if len(r["question"]) > 38 else "")
            lines.append(
                f"| {i} | {q_short} | {r['expected_article']} "
                f"| {'O' if r['keyword_hit'] else 'X'} "
                f"| {'O' if r['recall_hit'] else 'X'} "
                f"| {'O' if r['abstain'] else '-'} |")
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="RAG 평가")
    parser.add_argument("--mode", choices=["naive", "advanced", "both"],
                        default="both")
    parser.add_argument("--out", default=str(config.PROJECT_ROOT / "eval" / "results.md"))
    args = parser.parse_args()
    config.require_env()

    questions = load_questions()
    modes = ["naive", "advanced"] if args.mode == "both" else [args.mode]
    results = {m: run_mode(questions, m) for m in modes}

    md = render_markdown(results)
    print("\n" + md)
    Path(args.out).write_text(md, encoding="utf-8")
    print(f"결과 저장: {args.out}")


if __name__ == "__main__":
    main()
