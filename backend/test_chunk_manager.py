from app.ingestion.document_loader import load_document

from app.ingestion.chunk_manager import (
    create_document_chunks
)


# Load sample PDF
document = load_document(
    "sample_documents/test_document.pdf"
)

# Create chunks
chunks = create_document_chunks(
    document,
    chunk_size=100,
    overlap=20
)

print("\nTOTAL DOCUMENT CHUNKS:", len(chunks))

for chunk in chunks:

    print("\n--------------------------")

    print("Chunk ID:", chunk["chunk_id"])
    print("Document:", chunk["document_name"])
    print("Page:", chunk["page"])
    print("Section:", chunk["section"])
    print("Chunk Number:", chunk["chunk_number"])
    print("Text:", chunk["text"])