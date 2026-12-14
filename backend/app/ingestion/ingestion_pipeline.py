from app.ingestion.document_loader import load_document

from app.ingestion.chunk_manager import (
    create_document_chunks
)


def process_document(
    file_path,
    chunk_size=500,
    overlap=100
):
    """
    Complete document ingestion pipeline.

    Steps:
    1. Load document
    2. Extract text
    3. Clean text
    4. Create chunks
    5. Attach metadata
    """

    # Step 1: Load document
    document_data = load_document(file_path)

    # Step 2: Create chunks
    chunks = create_document_chunks(
        document_data,
        chunk_size=chunk_size,
        overlap=overlap
    )

    # Step 3: Prepare final result
    result = {
        "document_name": document_data["document_name"],
        "file_type": document_data["file_type"],
        "total_chunks": len(chunks),
        "chunks": chunks
    }

    return result