-- dapa-rag 스키마 (Supabase SQL Editor에서 실행)
-- 모든 객체명에 dapa_ 접두어: 기존 테이블·함수와의 충돌 방지

create extension if not exists vector;

-- 청크 테이블
create table if not exists dapa_rag_chunks (
  id            bigserial primary key,
  doc_id        text not null,          -- 파일명 stem (예: doc01_소요기획_소요결정)
  doc_title     text not null,          -- 문서 제목
  article_no    text not null,          -- 조문 라벨 (예: 제10조, 제63조의2)
  article_title text not null,          -- 조문 제목
  chunk_index   int  not null,          -- 문서 내 청크 순번
  content       text not null,          -- 맥락 헤더 + 본문 (임베딩·표시용)
  raw_content   text not null,          -- 원문 그대로
  metadata      jsonb default '{}'::jsonb,
  embedding     vector(1024),           -- Cohere embed-multilingual-v3.0 (1024차원)
  created_at    timestamptz default now(),
  unique (doc_id, chunk_index)          -- 재적재 upsert 멱등 보장
);

-- HNSW 코사인 인덱스
create index if not exists dapa_rag_chunks_embedding_idx
  on dapa_rag_chunks
  using hnsw (embedding vector_cosine_ops);

-- 유사도 검색 RPC (코사인 유사도 반환)
create or replace function dapa_match_chunks(
  query_embedding vector(1024),
  match_count     int,
  filter_doc_id   text default null
)
returns table (
  id            bigint,
  doc_id        text,
  doc_title     text,
  article_no    text,
  article_title text,
  chunk_index   int,
  content       text,
  raw_content   text,
  metadata      jsonb,
  similarity    float
)
language sql stable
as $$
  select
    c.id, c.doc_id, c.doc_title, c.article_no, c.article_title,
    c.chunk_index, c.content, c.raw_content, c.metadata,
    1 - (c.embedding <=> query_embedding) as similarity
  from dapa_rag_chunks c
  where filter_doc_id is null or c.doc_id = filter_doc_id
  order by c.embedding <=> query_embedding
  limit match_count;
$$;

-- 전체 삭제 RPC (--reset 용)
create or replace function dapa_truncate_chunks()
returns void
language plpgsql
as $$
begin
  truncate table dapa_rag_chunks restart identity;
end;
$$;
