import numpy as np

# Unit-length embeddings make cosine similarity a dot product: cos(q, x) = q · x
stored_embeddings = None
max_similarities = None  # m' for each training query q'


def store_training_embeddings(vectors):
    """Store unit-length training embeddings and each query's m'.

    m' is the highest cosine between a training query and any other
    training query. The query itself is left out: cosine with itself is 1,
    so including it would make every m' equal 1 and the division a no-op.
    """
    global stored_embeddings, max_similarities

    stored_embeddings = np.asarray(vectors, dtype=np.float32)
    norms = np.linalg.norm(stored_embeddings, axis=1, keepdims=True)
    stored_embeddings /= np.maximum(norms, 1e-12)

    if len(stored_embeddings) == 1:
        max_similarities = np.ones(1, dtype=np.float32)
        return

    pairwise = stored_embeddings @ stored_embeddings.T
    np.fill_diagonal(pairwise, -np.inf)
    max_similarities = np.maximum(pairwise.max(axis=1), 1e-12)


def similarity_scores(current_embedding):
    """S(q, q') = cos(q, q') / m' for every stored training query."""
    q = np.asarray(current_embedding, dtype=np.float32).copy()
    q /= max(float(np.linalg.norm(q)), 1e-12)

    cosines = stored_embeddings @ q
    nearest_cosine = cosines / max_similarities
    return nearest_cosine
    
