"""docs/*.md → 청킹 → Cohere 임베딩 → Supabase upsert.

사용법:
  python -m src.ingest             # 적재
  python -m src.ingest --dry-run   # 적재 없이 청크 통계만 출력
  python -m src.ingest --reset     # dapa_truncate_chunks 후 적재
"""
import argparse
from collections import defaultdict

from . import config
from .chunk import Chunk, chunk_all


def print_stats(chunks: list[Chunk]) -> None:
    """문서별 청크 수·평균/최대 크기 출력."""
    by_doc: dict[str, list[Chunk]] = defaultdict(list)
    for c in chunks:
        by_doc[c.doc_id].append(c)
    print(f"{'문서':<40} {'청크':>4} {'평균자':>6} {'최대자':>6} {'분할조문':>4}")
    print("-" * 68)
    for doc_id in sorted(by_doc):
        cs = by_doc[doc_id]
        sizes = [len(c.content) for c in cs]
        n_split = len({c.article_no for c in cs if c.metadata["parts_total"] > 1})
        print(f"{doc_id:<40} {len(cs):>4} {sum(sizes)//len(sizes):>6} {max(sizes):>6} {n_split:>4}")
    total_sizes = [len(c.content) for c in chunks]
    print("-" * 68)
    print(f"{'합계':<40} {len(chunks):>4} {sum(total_sizes)//len(total_sizes):>6} {max(total_sizes):>6}")


def ingest(reset: bool = False) -> None:
    config.require_env()
    from .clients import cohere_embed, get_supabase

    sb = get_supabase()
    if reset:
        sb.rpc(config.RPC_TRUNCATE, {}).execute()
        print("dapa_rag_chunks 테이블 초기화 완료")

    chunks = chunk_all()
    print(f"청크 {len(chunks)}개 임베딩 중 (배치 {config.EMBED_BATCH_SIZE})...")
    embeddings = cohere_embed([c.content for c in chunks], input_type="search_document")
    assert len(embeddings) == len(chunks)
    assert len(embeddings[0]) == config.EMBED_DIM, (
        f"임베딩 차원 불일치: {len(embeddings[0])} != {config.EMBED_DIM}")

    rows = []
    for c, emb in zip(chunks, embeddings):
        rows.append({
            "doc_id": c.doc_id,
            "doc_title": c.doc_title,
            "article_no": c.article_no,
            "article_title": c.article_title,
            "chunk_index": c.chunk_index,
            "content": c.content,
            "raw_content": c.raw_content,
            "metadata": c.metadata,
            "embedding": emb,
        })
    # unique(doc_id, chunk_index) 기준 upsert → 재실행 멱등
    batch = 100
    for i in range(0, len(rows), batch):
        sb.table(config.TABLE_NAME).upsert(
            rows[i:i + batch], on_conflict="doc_id,chunk_index"
        ).execute()
        print(f"  upsert {min(i + batch, len(rows))}/{len(rows)}")
    print("적재 완료")


def main() -> None:
    parser = argparse.ArgumentParser(description="문서 적재 파이프라인")
    parser.add_argument("--dry-run", action="store_true",
                        help="적재 없이 청크 통계만 출력")
    parser.add_argument("--reset", action="store_true",
                        help="dapa_truncate_chunks 호출 후 적재")
    args = parser.parse_args()

    if args.dry_run:
        print_stats(chunk_all())
        return
    ingest(reset=args.reset)


if __name__ == "__main__":
    main()
