"""조(條) 단위 청킹 + Contextual Retrieval 헤더 부착.

- 기본: 조문 1개 = 청크 1개
- 1,500자 초과 조문은 항(①②③…) 경계에서 2차 분할 (같은 조문 표시 유지)
- 각 청크 content 앞에 맥락 헤더:
  [출처: {훈령명} > {문서제목} > {조문라벨}({조문제목})]
"""
import re
from dataclasses import dataclass, field
from pathlib import Path

from .config import DOCS_DIR, MAX_CHUNK_CHARS

# 조문 헤더: 제10조(소요제기 기관 및 대상), 제13조의3(…), 제63조의2(…)
ARTICLE_RE = re.compile(r"^제\d+조(의\d+)?\([^)]+\)", re.MULTILINE)
# 항 경계: 줄 시작의 원문자 번호(①②③…)
CLAUSE_RE = re.compile(r"(?m)^(?=[①-⑳㉑-㉟㊱-㊿])")
# 메타 헤더의 훈령명: 「국방전력발전업무훈령」
ORDINANCE_RE = re.compile(r"「([^」]+)」")


@dataclass
class Chunk:
    doc_id: str            # 파일명 stem (예: doc01_소요기획_소요결정)
    doc_title: str         # 문서 제목 (# 헤더)
    article_no: str        # 조문 라벨 (예: 제10조, 제63조의2)
    article_title: str     # 조문 제목 (괄호 안)
    chunk_index: int       # 문서 내 청크 순번 (0-base)
    content: str           # 맥락 헤더 + 본문 (임베딩·표시용)
    raw_content: str       # 원문 그대로
    metadata: dict = field(default_factory=dict)


def parse_meta(text: str, path: Path) -> tuple[str, str]:
    """메타 헤더에서 (훈령명, 문서제목) 파싱."""
    doc_title = path.stem
    for line in text.splitlines():
        if line.startswith("# "):
            doc_title = line[2:].strip()
            break
    m = ORDINANCE_RE.search(text)
    ordinance = m.group(1) if m else "훈령"
    return ordinance, doc_title


def split_articles(text: str) -> list[tuple[str, str, str]]:
    """본문을 조문 단위로 분할. [(조문라벨, 조문제목, 조문전체원문), ...]"""
    body = text.split("\n---\n", 1)[-1]
    matches = list(ARTICLE_RE.finditer(body))
    articles = []
    for i, m in enumerate(matches):
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(body)
        raw = body[start:end].strip()
        header = m.group(0)  # 제N조(제목)
        label = header.split("(", 1)[0]
        title = header.split("(", 1)[1].rstrip(")")
        articles.append((label, title, raw))
    return articles


def split_long_article(raw: str) -> list[str]:
    """1,500자 초과 조문을 항(①②③) 경계에서 분할해 조각 리스트 반환."""
    if len(raw) <= MAX_CHUNK_CHARS:
        return [raw]
    # 항 경계 위치에서 세그먼트 분할 (첫 세그먼트는 조문 헤더 포함)
    positions = [m.start() for m in CLAUSE_RE.finditer(raw)]
    if not positions:
        # 항 구분이 없으면 문단 경계로 대체
        segments = [s + "\n" for s in raw.split("\n\n")]
    else:
        cuts = [0] + [p for p in positions if p > 0] + [len(raw)]
        cuts = sorted(set(cuts))
        segments = [raw[a:b] for a, b in zip(cuts, cuts[1:])]
    # 단일 항이 1,500자를 넘으면 문단(호·목) 경계로 폴백 분할
    flat: list[str] = []
    for seg in segments:
        if len(seg) > MAX_CHUNK_CHARS:
            flat.extend(p + "\n\n" for p in seg.split("\n\n") if p.strip())
        else:
            flat.append(seg)
    # 세그먼트를 1,500자 이내로 탐욕 병합
    pieces, buf = [], ""
    for seg in flat:
        if buf and len(buf) + len(seg) > MAX_CHUNK_CHARS:
            pieces.append(buf.strip())
            buf = seg
        else:
            buf += seg
    if buf.strip():
        pieces.append(buf.strip())
    return pieces


def chunk_document(path: Path) -> list[Chunk]:
    """문서 1개 → Chunk 리스트."""
    text = path.read_text(encoding="utf-8")
    ordinance, doc_title = parse_meta(text, path)
    chunks: list[Chunk] = []
    idx = 0
    for label, title, raw in split_articles(text):
        pieces = split_long_article(raw)
        for part_i, piece in enumerate(pieces):
            header = f"[출처: {ordinance} > {doc_title} > {label}({title})]"
            content = f"{header}\n{piece}"
            chunks.append(Chunk(
                doc_id=path.stem,
                doc_title=doc_title,
                article_no=label,
                article_title=title,
                chunk_index=idx,
                content=content,
                raw_content=piece,
                metadata={
                    "ordinance": ordinance,
                    "part": part_i,
                    "parts_total": len(pieces),
                    "source_file": path.name,
                },
            ))
            idx += 1
    return chunks


def chunk_all(docs_dir: Path = DOCS_DIR) -> list[Chunk]:
    """docs/*.md 전체 청킹."""
    chunks: list[Chunk] = []
    for path in sorted(docs_dir.glob("*.md")):
        chunks.extend(chunk_document(path))
    return chunks
