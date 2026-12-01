from functools import lru_cache
from typing import Any

from backend.foodguard_apis.connections import connect_lakebase

TABLE = "public.food_safety_knowledge"
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
EMBEDDING_DIMENSIONS = 384


@lru_cache(maxsize=1)
def _model() -> Any:
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(EMBEDDING_MODEL)


def embed_texts(texts: list[str]) -> list[list[float]]:
    return _model().encode(
        texts,
        batch_size=32,
        normalize_embeddings=True,
        show_progress_bar=len(texts) > 1,
    ).tolist()


def vector_literal(values: list[float]) -> str:
    return "[" + ",".join(f"{value:.8f}" for value in values) + "]"


def retrieve_knowledge(text: str, limit: int = 8) -> list[dict[str, Any]]:
    embedding = vector_literal(embed_texts([text])[0])
    connection = connect_lakebase()
    try:
        return [
            {
                "source": source,
                "page_number": page_number,
                "content": content,
                "similarity": float(similarity),
            }
            for source, page_number, content, similarity in connection.run(
                f"""
                SELECT source, page_number, content,
                    1 - (embedding <=> CAST(:embedding AS vector)) AS similarity
                FROM {TABLE}
                ORDER BY embedding <=> CAST(:embedding AS vector)
                LIMIT :limit
                """,
                embedding=embedding,
                limit=limit,
            )
        ]
    finally:
        connection.close()