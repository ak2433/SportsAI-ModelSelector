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


def _unit_query(current_embedding):
    q = np.asarray(current_embedding, dtype=np.float32).copy()
    q /= max(float(np.linalg.norm(q)), 1e-12)
    return q


def raw_cosines(current_embedding):
    """cos(q, q') for every stored training query (unit-length assumed)."""
    if stored_embeddings is None:
        raise RuntimeError("Call store_training_embeddings() first")
    return stored_embeddings @ _unit_query(current_embedding)


def max_cosine(current_embedding):
    """Highest raw cosine to the bank — use this for the Jev on/off gate."""
    return float(raw_cosines(current_embedding).max())


def similarity_scores(current_embedding):
    """S(q, q') = cos(q, q') / m' for every stored training query."""
    if max_similarities is None:
        raise RuntimeError("Call store_training_embeddings() first")
    return raw_cosines(current_embedding) / max_similarities


def load_bank_embeddings(path):
    """Load a .npy bank and register it for routing."""
    vectors = np.load(path)
    store_training_embeddings(vectors)
    return stored_embeddings
