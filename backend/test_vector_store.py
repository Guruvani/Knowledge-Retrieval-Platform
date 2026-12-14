from app.ingestion.ingestion_pipeline import process_document

from app.services.embedding_service import EmbeddingService

from app.services.vector_store import VectorStore


print("\nSTEP 1: PROCESSING DOCUMENT")

# Load, clean and chunk PDF
result = process_document(
    file_path="sample_documents/test_document.pdf",
    chunk_size=100,
    overlap=20
)

chunks = result["chunks"]

print("Document:", result["document_name"])
print("Total chunks:", len(chunks))


print("\nSTEP 2: GENERATING EMBEDDINGS")

# Load embedding model
embedding_service = EmbeddingService()

texts = [
    chunk["text"]
    for chunk in chunks
]

embeddings = embedding_service.generate_embeddings(texts)

print("Generated embeddings:", len(embeddings))


print("\nSTEP 3: CONNECTING TO CHROMADB")

# Connect to vector database
vector_store = VectorStore()

print("Existing stored chunks:", vector_store.get_total_chunks())


print("\nSTEP 4: STORING DOCUMENT CHUNKS")

# Store text, embeddings and metadata
vector_store.store_chunks(
    chunks=chunks,
    embeddings=embeddings
)

print("Total stored chunks:", vector_store.get_total_chunks())


print("\nSTEP 5: SEARCHING RELEVANT INFORMATION")

# User query
query = "What is normalization in DBMS?"

print("User Query:", query)

# Convert query into embedding
query_embedding = embedding_service.generate_embedding(query)

# Search similar chunks
search_results = vector_store.search_similar(
    query_embedding=query_embedding,
    top_k=3
)


print("\nRETRIEVED RESULTS")
print("--------------------------------")

if search_results:

    documents = search_results["documents"][0]
    metadatas = search_results["metadatas"][0]
    distances = search_results["distances"][0]

    for index, document in enumerate(documents):

        print(f"\nResult {index + 1}")

        print("Text:", document)
        print("Metadata:", metadatas[index])
        print("Distance:", distances[index])

else:

    print("No relevant information found.")

print("\nVECTOR SEARCH TEST COMPLETED!")