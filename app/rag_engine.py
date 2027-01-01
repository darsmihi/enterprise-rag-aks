import os
import time
import uuid
from pypdf import PdfReader
from google import genai
from google.genai import types
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct

COLLECTION_NAME = "enterprise_docs"
EMBEDDING_MODEL = "gemini-embedding-001"
CHAT_MODEL = os.getenv("MODEL_NAME", "gemini-3.5-flash-lite")


def get_gemini_client() -> genai.Client:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY environment variable is missing.")
    return genai.Client(api_key=api_key)


def get_qdrant_client() -> QdrantClient:
    host = os.getenv("QDRANT_HOST", "localhost")
    port = int(os.getenv("QDRANT_PORT", "6333"))
    return QdrantClient(host=host, port=port)


def ensure_collection(qdrant: QdrantClient):
    if not qdrant.collection_exists(COLLECTION_NAME):
        qdrant.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=VectorParams(size=768, distance=Distance.COSINE),
        )


def chunk_text(text: str, chunk_size: int = 1500, overlap: int = 200) -> list[str]:
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end].strip())
        start += chunk_size - overlap
    return [c for c in chunks if c]


def ingest_pdf(file_path: str, filename: str) -> int:
    reader = PdfReader(file_path)
    full_text = "\n".join(page.extract_text() or "" for page in reader.pages)
    chunks = chunk_text(full_text)
    if not chunks:
        raise ValueError("No readable text found in this PDF.")

    print(f"Extracted {len(chunks)} chunks from {filename}. Generating batch embeddings...")

    gemini = get_gemini_client()
    qdrant = get_qdrant_client()
    ensure_collection(qdrant)

    points = []
    batch_size = 20  # ~7,500 tokens per batch to stay safely under 30k tokens/min Free Tier

    for i in range(0, len(chunks), batch_size):
        batch = chunks[i : i + batch_size]
        emb_res = gemini.models.embed_content(
            model=EMBEDDING_MODEL,
            contents=batch,
            config=types.EmbedContentConfig(output_dimensionality=768),
        )
        for chunk, emb in zip(batch, emb_res.embeddings):
            points.append(
                PointStruct(
                    id=str(uuid.uuid4()),
                    vector=emb.values,
                    payload={"text": chunk, "source": filename},
                )
            )
        print(f"Embedded {min(i + batch_size, len(chunks))}/{len(chunks)} chunks...")

        # Pause between batches if more chunks remain
        if i + batch_size < len(chunks):
            time.sleep(16)

    qdrant.upsert(collection_name=COLLECTION_NAME, points=points)
    print("Upload to Qdrant complete!")
    return len(points)


def answer_question(question: str) -> dict:
    gemini = get_gemini_client()
    qdrant = get_qdrant_client()

    if not qdrant.collection_exists(COLLECTION_NAME):
        return {"answer": "No documents uploaded yet. Please index a PDF in Section 1 first.", "sources": []}

    q_emb = gemini.models.embed_content(
        model=EMBEDDING_MODEL,
        contents=question,
        config=types.EmbedContentConfig(output_dimensionality=768),
    ).embeddings[0].values

    hits = qdrant.query_points(collection_name=COLLECTION_NAME, query=q_emb, limit=3).points
    if not hits:
        return {"answer": "No matching information found in the uploaded documents.", "sources": []}

    context = "\n\n---\n\n".join(hit.payload["text"] for hit in hits)
    sources = list({hit.payload["source"] for hit in hits})

    prompt = (
        "You are an enterprise knowledge assistant. Answer the question strictly using "
        "the context below. If the answer is not in the context, say you don't know.\n\n"
        f"Context:\n{context}\n\nQuestion: {question}"
    )
    response = gemini.models.generate_content(model=CHAT_MODEL, contents=prompt)
    return {"answer": response.text, "sources": sources}
