# -*- coding: utf-8 -*-
"""두 훈령 원문에서 실무 빈출 주제별 조문 묶음을 잘라 문서 10건을 생성한다.

원문은 무수정 원칙 — 조문 텍스트는 그대로 두고, 문서 상단에 출처 메타 헤더만 붙인다.
"""
import re
import pathlib

RAW = pathlib.Path(__file__).resolve().parent.parent / "docs_raw"
OUT = pathlib.Path(__file__).resolve().parent.parent / "docs"
OUT.mkdir(exist_ok=True)

SOURCES = {
    "JW": {
        "file": RAW / "국방전력발전업무훈령_전문.txt",
        "name": "국방전력발전업무훈령",
        "no": "국방부훈령 제3184호",
        "date": "2026. 7. 1. 시행",
    },
    "BS": {
        "file": RAW / "방위사업관리규정_전문.txt",
        "name": "방위사업관리규정",
        "no": "방위사업청훈령 제969호",
        "date": "2026. 5. 18. 시행",
    },
}

ART_RE = re.compile(r"^(제(\d+)조(?:의(\d+))?)\(([^)]+)\)")


def parse_articles(text: str):
    """본문을 조문 블록 dict로 파싱. 부칙 이후는 버린다."""
    # 본문과 부칙 분리 (줄 전체가 '부칙'인 첫 지점)
    lines = text.splitlines()
    body_end = len(lines)
    for i, ln in enumerate(lines):
        if re.match(r"^\s*부\s*칙", ln) and i > 50:
            body_end = i
            break
    articles = {}  # key: (조번호, 가지번호) -> {"title", "lines"}
    cur = None
    for ln in lines[:body_end]:
        m = ART_RE.match(ln)
        if m:
            key = (int(m.group(2)), int(m.group(3) or 0))
            # 동일 키 중복(원문 내 표기 이상)이면 첫 등장만 유지
            if key in articles:
                cur = None
                continue
            cur = key
            articles[key] = {"label": m.group(1), "title": m.group(4), "lines": [ln]}
        elif cur is not None:
            # 장/절 표제를 만나면 조문 종료
            if re.match(r"^제\d+장\s|^제\d+절\s", ln):
                cur = None
            else:
                articles[cur]["lines"].append(ln)
    return articles


def art_range(lo, hi):
    """제lo조~제hi조 (가지조문 포함) 키 선택자."""
    return lambda k: lo <= k[0] <= hi


def art_list(*specs):
    """(조, 가지) 명시 목록 선택자. 정수면 가지 전부 포함."""
    def sel(k):
        for s in specs:
            if isinstance(s, tuple):
                if k == s:
                    return True
            elif k[0] == s:
                return True
        return False
    return sel


# 문서 10건 정의: (파일명, 제목, 출처, 선택자, 주제 설명)
DOCS = [
    ("doc01_소요기획_소요결정.md", "무기체계 소요제기 및 소요결정", "JW",
     art_list(10, 11, 12, 13, 14, 15, 17),
     "소요제기 기관·대상, 소요결정기관, 소요 문서·원칙·절차, 작전운용성능(ROC) 결정, 소요제기서 작성"),
    ("doc02_소요검증_소요수정.md", "소요의 수정과 소요검증", "JW",
     art_range(26, 35),
     "소요 수정, 전력화시기·소요량 수정, 작전운용성능 수정, 소요검증 대상·절차·소요분석·결과 처리"),
    ("doc03_국방중기계획_예산.md", "국방중기계획과 예산 편성·집행", "JW",
     art_range(37, 47),
     "국방중기계획 작성, 총사업비 관리, 예산편성·집행, 단계별 분석평가"),
    ("doc04_시험평가.md", "무기체계 시험평가", "JW",
     art_range(59, 69),
     "시험평가 구분, 계획 수립·확정, 결과 판정·보고, 통합시험평가팀, 개발시험평가·운용시험평가"),
    ("doc05_사업추진방법_총칙.md", "방위사업 총칙과 사업추진방법", "BS",
     art_list(1, 2, 3, 7, 25, (25, 2), (25, 3), 26),
     "훈령의 목적·적용범위, 통합사업관리, 사업추진방법 구분, 국내 우선 원칙, 업무 분장"),
    ("doc06_제안요청_제안서평가.md", "제안요청서 작성과 제안서 평가", "BS",
     art_range(27, 31),
     "제안요청서 작성, 입찰·사업 공고, 제안서 접수·평가, 사업검증 의뢰, 사업 예비설명회"),
    ("doc07_통합사업관리팀_선행연구.md", "통합사업관리팀과 선행연구", "BS",
     art_list(32, 33, 34, 35, 36, 37, 40),
     "통합사업관리팀(IPT) 구성·임무·운영, 사전개념연구, 선행연구 수행, 운용요구서, 사업추진기본전략 수정"),
    ("doc08_연구개발_탐색개발.md", "무기체계 연구개발 절차와 탐색개발", "BS",
     art_list(56, 58, 67, 68, 69, 70, 71, 72, 73, 74),
     "무기체계 연구개발 기본절차, 탐색개발 기본계획·실행계획·수행·결과 조치"),
    ("doc09_체계개발_양산.md", "체계개발과 양산", "BS",
     art_list(75, 76, 77, 79, 81, (81, 2), 82, 83, 84),
     "체계개발 기본계획·실행계획·수행·결과 조치, 전투용 적합, 양산 사업관리·계약"),
    ("doc10_구매사업.md", "구매사업 절차와 기종결정", "BS",
     art_list(119, 120, 121, 122, 123, 124, 125, 129, 130),
     "구매 추진 원칙, 구매계획서·구매요구서, 납품·인수, 국외구매 절차, 기종결정 평가요소"),
]


def main():
    parsed = {k: parse_articles(v["file"].read_text(encoding="utf-8")) for k, v in SOURCES.items()}
    total_chars = 0
    for fname, title, src_key, sel, desc in DOCS:
        src = SOURCES[src_key]
        arts = [v for k, v in sorted(parsed[src_key].items()) if sel(k)]
        labels = ", ".join(a["label"] for a in arts)
        body = "\n\n".join("\n".join(a["lines"]).strip() for a in arts)
        header = (
            f"# {title}\n\n"
            f"- 출처: 「{src['name']}」({src['no']}, {src['date']}) — 원문 무수정 발췌\n"
            f"- 수록 조문: {labels}\n"
            f"- 주제: {desc}\n"
            f"- 출처 URL: 국가법령정보센터(law.go.kr)\n\n---\n\n"
        )
        out = OUT / fname
        out.write_text(header + body + "\n", encoding="utf-8")
        n = len(body)
        total_chars += n
        print(f"{fname}: 조문 {len(arts)}개, {n:,}자")
    print(f"\n합계 본문 {total_chars:,}자 (약 {total_chars//1800}쪽 분량, A4 1,800자/쪽 기준)")


if __name__ == "__main__":
    main()
