import faiss
import numpy as np

# Dimension for all-MiniLM-L6-v2
dimension = 384

# In-memory FAISS index (replaced by Postgres + pgvector in the next phase)
index = faiss.IndexFlatL2(dimension)

# Store original texts
stored_texts = []


def add_texts_with_embeddings(texts: list, embeddings: list):
    """
    Store texts + embeddings
    """
    vectors = np.array(embeddings, dtype="float32")
    index.add(vectors)
    stored_texts.extend(texts)


def search(query_embedding, top_k=3):
    """
    Search most similar chunks
    """
    if index.ntotal == 0:
        return []

    query_vector = np.array([query_embedding], dtype="float32")
    distances, indices = index.search(query_vector, top_k)

    results = []

    for idx in indices[0]:
        # Skip invalid indices
        if idx == -1:
            continue
        if idx < len(stored_texts):
            results.append(stored_texts[idx])

    return results


def reset_index():
    global index, stored_texts

    index = faiss.IndexFlatL2(dimension)
    stored_texts = []

    return True
