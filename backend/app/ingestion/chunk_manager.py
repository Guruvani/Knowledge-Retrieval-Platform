from app.ingestion.text_processor import (
    clean_text,
    split_into_chunks
)


def create_document_chunks(
    document_data,
    chunk_size=500,
    overlap=100
):
    """
    Clean extracted document content and create
    chunks with source metadata.
    """

    document_name = document_data["document_name"]

    final_chunks = []

    for item in document_data["content"]:

        cleaned_text = clean_text(item["text"])

        if not cleaned_text:
            continue

        text_chunks = split_into_chunks(
            cleaned_text,
            chunk_size=chunk_size,
            overlap=overlap
        )

        for chunk_index, chunk_text in enumerate(
            text_chunks,
            start=1
        ):

            final_chunks.append({
                "chunk_id": f"{document_name}_chunk_{len(final_chunks) + 1}",
                "document_name": document_name,
                "text": chunk_text,
                "page": item["page"],
                "section": item["section"],
                "chunk_number": chunk_index
            })

    return final_chunks