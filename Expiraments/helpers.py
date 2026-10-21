import numpy as np

# Optimization note: If you normalize every embedding to unit length ahead of time, cosine similarity becomes a simple dot product: cos⁡(q,xi)=q⋅xi

stored_embeddings = []

def normalize_query_embeddings(vector):
    stored_embeddings = np.asarray(vector, dtype=np.float32)
    # Normalize once
    norms = np.linalg.norm(stored_embeddings, axis=1, keepdims=True)
    stored_embeddings /= np.maximum(norms, 1e-12)

def find_most_similar(current_embedding):
    q = np.asarray(current_embedding, dtype=np.float32)

    # Normalize the current query
    q /= max(np.linalg.norm(q), 1e-12)

    # Cosine similarities; one optimized matrix-vector operation
    scores = stored_embeddings @ q
    
    return np.argmax(scores) # Must normalize this according to paper
