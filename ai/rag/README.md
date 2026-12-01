# Food safety RAG

The knowledge PDFs are chunked and embedded with
`sentence-transformers/all-MiniLM-L6-v2`. Qwen3 0.6B is a text-generation
model and does not provide embeddings, so it generates checklist
recommendations from the retrieved knowledge and Gold inspection citations.

On CPU-only machines, install CPU PyTorch before the backend requirements so
pip does not download the CUDA build. Then run from the project root:

```sh
python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r backend/foodguard_apis/requirements.txt
PYTHONPATH=.:backend/foodguard_apis python -m ai.rag.build_index
```

The script extracts text from both PDFs in `knowledge/`, stores 384-dimensional
vectors and page-tagged chunks in the Lakebase table
`public.food_safety_knowledge`, and builds a cosine-similarity index. Re-running
it replaces those two sources. FastAPI retrieves the nearest chunks when
generating corrective-action checklist recommendations, processing citations
in batches of five to keep each model prompt focused. Keep the checklist within
the PoC soft limit of 50 items.