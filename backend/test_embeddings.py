from app.services.embedding_service import EmbeddingService


# Initialize embedding service
embedding_service = EmbeddingService()


# Sample document chunks
texts = [
    "Database Management System is used to manage data.",
    "Normalization reduces data redundancy.",
    "Artificial Intelligence enables machines to perform intelligent tasks."
]


# Generate embeddings
embeddings = embedding_service.generate_embeddings(texts)


print("\nEMBEDDING TEST SUCCESSFUL!")
print("--------------------------------")

print("Total texts:", len(texts))
print("Total embeddings:", len(embeddings))

for index, embedding in enumerate(embeddings, start=1):

    print(f"\nEmbedding {index}")
    print("Vector dimensions:", len(embedding))
    print("First 5 values:", embedding[:5])
    