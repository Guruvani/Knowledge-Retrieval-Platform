from sentence_transformers import SentenceTransformer


class EmbeddingService:

    def __init__(self):

        self.model_name = "sentence-transformers/all-MiniLM-L6-v2"

        print("Loading embedding model...")

        self.model = SentenceTransformer(
            self.model_name
        )

        print("Embedding model loaded successfully!")

    def generate_embedding(self, text):

        if not text or not text.strip():
            raise ValueError("Text cannot be empty.")

        embedding = self.model.encode(text)

        return embedding.tolist()

    def generate_embeddings(self, texts):

        if not texts:
            return []

        embeddings = self.model.encode(texts)

        return embeddings.tolist()