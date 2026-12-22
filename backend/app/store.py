import os

import psycopg
from pgvector import Vector
from pgvector.psycopg import register_vector

from app.rag import EMBED_DIM
from app.schemas import AppError

SCHEMA = f"""
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS chunks (
    id BIGSERIAL PRIMARY KEY,
    session_id TEXT NOT NULL,
    file_name TEXT NOT NULL,
    page INT,
    kind TEXT NOT NULL DEFAULT 'text',
    content TEXT NOT NULL,
    thumbnail BYTEA,
    embedding VECTOR({EMBED_DIM}) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS chunks_embedding_idx ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS chunks_session_idx ON chunks (session_id, file_name);
"""
_schema_ready = False


def connect() -> psycopg.Connection:
    """Open a connection, creating the table and indexes the first time."""
    global _schema_ready
    url = os.getenv("DATABASE_URL")
    if not url:
        raise AppError(503, "The database is not configured (DATABASE_URL is not set).")
    try:
        conn = psycopg.connect(url, autocommit=True, connect_timeout=15)
    except psycopg.OperationalError:
        raise AppError(503, "The database is unreachable. Please try again in a minute.")
    if not _schema_ready:
        conn.execute(SCHEMA)
        _schema_ready = True
    register_vector(conn)
    return conn


def file_pages(session_id: str) -> dict[str, int]:
    """File names in a session, each with its number of PDF pages (0 for other files)."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT file_name, count(DISTINCT page) FROM chunks WHERE session_id = %s GROUP BY file_name",
            (session_id,),
        ).fetchall()
    return dict(rows)


def replace_file(session_id: str, file_name: str, rows: list[tuple], vectors: list) -> None:
    """rows are (page, kind, content, thumbnail) tuples, one per vector."""
    # Delete expired rows and any earlier copy of this file, then insert the new rows.
    with connect() as conn, conn.transaction():
        conn.execute("DELETE FROM chunks WHERE created_at < now() - interval '24 hours'")
        conn.execute("DELETE FROM chunks WHERE session_id = %s AND file_name = %s", (session_id, file_name))
        with conn.cursor() as cur:
            cur.executemany(
                """INSERT INTO chunks (session_id, file_name, page, kind, content, thumbnail, embedding)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                [(session_id, file_name, *row, Vector(vec)) for row, vec in zip(rows, vectors)],
            )


def search(session_id: str, vector: list[float], k: int) -> list[dict]:
    """The k chunks of this session closest to the vector, with cosine similarity as score."""
    with connect() as conn:
        conn.execute("SET hnsw.iterative_scan = strict_order")  # keep scanning until k rows pass the filter
        rows = conn.execute(
            """SELECT file_name, page, kind, content, thumbnail, 1 - (embedding <=> %(v)s) AS score
               FROM chunks WHERE session_id = %(s)s ORDER BY embedding <=> %(v)s LIMIT %(k)s""",
            {"v": Vector(vector), "s": session_id, "k": k},
        ).fetchall()
    keys = ("file_name", "page", "kind", "content", "thumbnail", "score")
    return [dict(zip(keys, row)) for row in rows]


def delete_file(session_id: str, file_name: str) -> int:
    with connect() as conn:
        return conn.execute(
            "DELETE FROM chunks WHERE session_id = %s AND file_name = %s", (session_id, file_name)
        ).rowcount


def clear_session(session_id: str) -> int:
    with connect() as conn:
        return conn.execute("DELETE FROM chunks WHERE session_id = %s", (session_id,)).rowcount
