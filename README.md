# dapa-rag — 방위사업청 훈령 RAG 검색·답변 시스템

방위사업청 실물 훈령 2종에서 발췌한 문서 10건을 대상으로 하는 RAG(검색 증강 생성) 시스템입니다.
Naive RAG와 Advanced RAG(질의확장 + Rerank)를 나란히 비교합니다.

## 1. 프로젝트 개요

- **데이터**: 방위사업청 실물 훈령 2종 발췌 문서 10건 (`docs/*.md`)
  - 「국방전력발전업무훈령」(국방부훈령 제3184호) — doc01~doc04
  - 「방위사업관리규정」(방위사업청훈령 제969호) — doc05~doc10
  - 출처: 국가법령정보센터(law.go.kr), 원문 무수정 발췌
- **구성 요소**
  - 청킹: 조(條) 단위 + Contextual Retrieval 맥락 헤더
  - 벡터 DB: Supabase pgvector (HNSW 코사인 인덱스)
  - 임베딩: Cohere `embed-multilingual-v3.0` (1024차원)
  - 챗 모델: OpenRouter (기본 `google/gemini-2.5-flash`)
  - 리랭커: Cohere `rerank-v3.5`
  - 평가: 정답 세트 20건, 정확성 / Recall@5 / abstain 오작동율

## 2. 아키텍처

```mermaid
flowchart TB
    subgraph 적재["적재 (src/ingest.py)"]
        A[docs/*.md 10건] --> B["조 단위 청킹<br/>+ 맥락 헤더 (src/chunk.py)"]
        B --> C["Cohere 임베딩<br/>search_document, 96개 배치"]
        C --> D[("Supabase pgvector<br/>dapa_rag_chunks")]
    end

    subgraph 질의["질의 (src/rag.py)"]
        Q[질문] --> N["Naive: 질문 임베딩<br/>→ dapa_match_chunks top-5"]
        Q --> E["Advanced: LLM 질의확장<br/>멀티쿼리 3 + HyDE 1"]
        E --> F["5개 질의 × top-8 검색<br/>→ 중복제거(최고 유사도)"]
        F --> G["Cohere Rerank v3.5<br/>→ top-5"]
        N --> H["OpenRouter 답변 생성<br/>(조문 근거 강제, 추측 금지)"]
        G --> H
    end

    D -.-> N
    D -.-> F
    H --> R["answer / citations /<br/>abstain / mode / latency_ms"]
```

## 3. Naive vs Advanced 비교

| 구분 | Naive RAG | Advanced RAG |
|------|-----------|--------------|
| 질의 | 원 질문 1개 | 원 질문 + 멀티쿼리 3 + HyDE 가상 조문 1 (총 5개) |
| 검색 | top-5 | 질의별 top-8 → 중복제거(최고 유사도 유지) |
| 재정렬 | 없음 (임베딩 유사도 순) | Cohere `rerank-v3.5`로 top-5 재정렬 |
| 비용/지연 | LLM 1회 호출, 빠름 | LLM 2회 + 임베딩 5개 + rerank, 느림 |
| 강점 | 단순·저비용 | 어휘 불일치(용어 차이)·모호한 질문에 강함 |

## 4. 설치·실행 절차

### 4-1. Supabase 스키마 생성

Supabase 프로젝트의 SQL Editor에서 `sql/schema.sql` 전체를 실행합니다.
(pgvector 확장, `dapa_rag_chunks` 테이블, HNSW 인덱스, RPC 2종 생성)

### 4-2. 환경변수

```bash
cp .env.example .env
# SUPABASE_URL, SUPABASE_SERVICE_KEY, COHERE_API_KEY, OPENROUTER_API_KEY 입력
```

### 4-3. 의존성 설치 및 적재

```bash
pip install -r requirements.txt

python -m src.ingest --dry-run   # 적재 없이 청크 통계 확인
python -m src.ingest             # 임베딩 + Supabase upsert (재실행 멱등)
python -m src.ingest --reset     # 테이블 비우고 재적재
```

### 4-4. 질의

```bash
# CLI (naive | advanced | both)
python -m src.query "소요제기 기관은 어디인가?" --mode both

# Streamlit UI (좌우 2컬럼 비교)
streamlit run app.py
```

### 4-5. 평가

```bash
python -m src.eval --mode both   # eval/results.md에 결과 저장
```

## 5. 평가 방법·지표

정답 세트는 `eval/questions.csv` 20건(문서당 2건)이며, 각 질문은 해당 조문 원문에서
실제로 답이 나오는 것만 수록했습니다(작성 시 조문 원문 대조 검증 완료).

| 지표 | 정의 |
|------|------|
| 정확성 | 답변에 `expected_keyword`(핵심 구절)가 포함된 비율. abstain은 실패로 간주 |
| Recall@5 | 검색 top-5 안에 `expected_doc`의 `expected_article` 청크가 포함된 비율 |
| abstain 오작동율 | 답이 존재하는 질문에 "규정에서 찾을 수 없습니다"로 답한 비율 (낮을수록 좋음) |

결과는 `eval/results_TEMPLATE.md` 형식의 markdown 표로 출력됩니다.

### 실측 결과 (2026-07-07, google/gemini-2.5-flash)

| 모드 | 정확성(keyword 포함) | Recall@5 | abstain 오작동율 | 평균 latency(ms) |
|------|---------------------|----------|------------------|------------------|
| naive | 100.0% | 100.0% | 0.0% | 2,737 |
| advanced | 100.0% | 100.0% | 0.0% | 7,381 |

- 20문항 전 항목에서 두 모드 모두 정답·정근거를 산출했습니다. 상세 문항별 표는 [`eval/results.md`](eval/results.md) 참조.
- 두 모드가 동점인 이유: 문서 10건·109청크의 소규모 코퍼스에서는 조 단위 청킹 + 맥락 헤더만으로도
  1차 벡터 검색이 정답 조문을 안정적으로 상위에 올립니다. Advanced(멀티쿼리+HyDE+Rerank)의 효과는
  리랭크 점수에서 관찰됩니다 — 예: "입찰공고 며칠" 질문에서 정답 조문(제27조)의 rerank 점수 0.876으로
  1위 확정(벡터 유사도 0.70). 코퍼스가 커지고 동의어 질문이 늘수록 격차가 벌어지는 구조입니다.
- Advanced의 대가: 질의확장 LLM 1회 + 5질의 검색 + 리랭크로 평균 지연이 약 2.7배(2.7s → 7.4s)입니다.

## 6. 설계 근거

- **조(條) 단위 청킹**: 훈령은 조문이 자기완결적 의미 단위입니다. 고정 길이 분할은
  항·호 나열을 중간에서 자르지만, 조 단위는 "제N조가 근거"라는 인용 단위와 검색 단위가
  일치해 근거 표기(citation)가 정확해집니다. 1,500자 초과 조문만 항(①②③) 경계에서
  2차 분할하되 같은 조문 표시를 유지합니다. 또한 각 청크 앞에
  `[출처: 훈령명 > 문서제목 > 조문라벨(조문제목)]` 맥락 헤더를 붙여(Contextual Retrieval)
  청크 단독으로도 소속 규정을 식별할 수 있게 했습니다.
- **`dapa_` 접두어**: 공용 Supabase 프로젝트에서 기존 테이블·함수명과의 충돌을
  방지하기 위해 모든 DB 객체(테이블·인덱스·RPC)에 접두어를 붙였습니다.
- **HNSW 선택**: IVFFlat은 데이터 적재 후 인덱스를 만들어야 하고 리스트 수 튜닝이
  필요하지만, HNSW는 빈 테이블에 먼저 생성해도 삽입되며 재현율(recall)이 높고
  이 규모(수백 청크)에서 관리 부담이 없습니다.
- **차원 1024 일치 경고**: 스키마의 `vector(1024)`는 Cohere `embed-multilingual-v3.0`의
  출력 차원과 반드시 일치해야 합니다. 임베딩 모델을 바꾸면(예: 1536차원 모델)
  스키마의 벡터 차원과 `src/config.py`의 `EMBED_DIM`을 함께 수정하고 전체 재적재해야
  합니다. 차원이 다르면 적재/검색 시 오류가 나거나 유사도가 무의미해집니다.
  (`src/ingest.py`가 적재 전 차원을 assert로 검증합니다.)

## 7. 디렉터리 구조

```
dapa-rag/
├── docs/                  # 훈령 발췌 문서 10건 (수정 금지)
├── docs_raw/              # 훈령 원문 2건 (수정 금지)
├── scripts/extract_docs.py
├── sql/schema.sql         # Supabase 스키마 (테이블·HNSW·RPC)
├── src/
│   ├── config.py          # .env 로드, 키 검증, 상수
│   ├── chunk.py           # 조 단위 청킹 + 맥락 헤더
│   ├── clients.py         # Cohere·OpenRouter REST(requests), Supabase, 재시도
│   ├── ingest.py          # 적재 파이프라인 (--dry-run / --reset)
│   ├── rag.py             # Naive / Advanced RAG
│   ├── query.py           # CLI
│   └── eval.py            # 평가 하네스
├── eval/
│   ├── questions.csv      # 정답 세트 20건
│   └── results_TEMPLATE.md
├── app.py                 # Streamlit UI
├── requirements.txt
└── .env.example
```
