import logging
from pathlib import Path
from typing import Any

from pypdf import PdfReader

from ai.rag.retrieval import (
    EMBEDDING_DIMENSIONS,
    TABLE,
    embed_texts,
    vector_literal,
)
from backend.foodguard_apis.connections import connect_lakebase

KNOWLEDGE_DIR = Path(__file__).with_name("knowledge")
DOCUMENTS = (
    "chicago-il-1.pdf",
    "FDA-FoodCode2022-FullDocument-01182023_0.pdf",
)
CHUNK_SIZE = 1200
CHUNK_OVERLAP = 180
INSERT_BATCH_SIZE = 10
logger = logging.getLogger(__name__)

CREATE_TABLE = f"""
CREATE TABLE IF NOT EXISTS {TABLE} (
    source TEXT NOT NULL,
    page_number INTEGER NOT NULL,
    chunk_index INTEGER NOT NULL,
    content TEXT NOT NULL,
    embedding vector({EMBEDDING_DIMENSIONS}) NOT NULL,
    PRIMARY KEY (source, page_number, chunk_index)
)
"""

CREATE_INDEX = f"""
CREATE INDEX IF NOT EXISTS food_safety_knowledge_embedding_idx
ON {TABLE} USING hnsw (embedding vector_cosine_ops)
"""


def _split_page(text: str) -> list[str]:
    text = " ".join(text.split())
    chunks = []
    start = 0
    while start < len(text):
        end = min(start + CHUNK_SIZE, len(text))
        if end < len(text):
            boundary = text.rfind(" ", start, end)
            if boundary > start:
                end = boundary
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end == len(text):
            break
        start = max(start + 1, end - CHUNK_OVERLAP)
    return chunks


def _read_documents() -> list[tuple[str, int, int, str]]:
    chunks = []
    for filename in DOCUMENTS:
        path = KNOWLEDGE_DIR / filename
        if not path.is_file():
            raise FileNotFoundError(f"Knowledge PDF not found: {path}")
        for page_number, page in enumerate(PdfReader(path).pages, start=1):
            for chunk_index, content in enumerate(
                _split_page(page.extract_text() or "")
            ):
                chunks.append(
                    (filename, page_number, chunk_index, content)
                )
    if not chunks:
        raise ValueError("No searchable text was extracted from the PDFs.")
    return chunks


def _insert_batch(
    connection: Any,
    rows: list[tuple[str, int, int, str, list[float]]],
) -> None:
    parameters = {}
    values = []
    for index, (source, page, chunk, content, embedding) in enumerate(rows):
        names = {
            key: f"{key}_{index}"
            for key in ("source", "page", "chunk", "content", "embedding")
        }
        parameters.update(
            {
                names["source"]: source,
                names["page"]: page,
                names["chunk"]: chunk,
                names["content"]: content,
                names["embedding"]: vector_literal(embedding),
            }
        )
        values.append(
            f"(:{names['source']}, :{names['page']}, :{names['chunk']}, "
            f":{names['content']}, CAST(:{names['embedding']} AS vector))"
        )
    connection.run(
        f"""
        INSERT INTO {TABLE}
            (source, page_number, chunk_index, content, embedding)
        VALUES {", ".join(values)}
        ON CONFLICT (source, page_number, chunk_index) DO UPDATE SET
            content = EXCLUDED.content,
            embedding = EXCLUDED.embedding
        """,
        **parameters,
    )


def main() -> None:
    from logging_config import configure_logging

    configure_logging()
    logger.info("Building food-safety knowledge index")
    chunks = _read_documents()
    logger.info("Extracted knowledge chunks count=%d", len(chunks))
    embeddings = embed_texts([content for _, _, _, content in chunks])
    rows = [
        (*chunk, embedding)
        for chunk, embedding in zip(chunks, embeddings, strict=True)
    ]

    connection = connect_lakebase(timeout=120)
    try:
        connection.run("BEGIN")
        connection.run("CREATE EXTENSION IF NOT EXISTS vector")
        connection.run(CREATE_TABLE)
        for filename in DOCUMENTS:
            connection.run(
                f"DELETE FROM {TABLE} WHERE source = :source",
                source=filename,
            )
        for start in range(0, len(rows), INSERT_BATCH_SIZE):
            _insert_batch(
                connection,
                rows[start : start + INSERT_BATCH_SIZE],
            )
            logger.debug(
                "Stored knowledge chunks through=%d total=%d",
                min(start + INSERT_BATCH_SIZE, len(rows)),
                len(rows),
            )
        connection.run(CREATE_INDEX)
        connection.run("COMMIT")
    finally:
        connection.close()

    logger.info("Stored knowledge chunks count=%d table=%s", len(rows), TABLE)


if __name__ == "__main__":
    main()
