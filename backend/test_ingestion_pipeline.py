from app.ingestion.ingestion_pipeline import process_document


result = process_document(
    file_path="sample_documents/test_document.pdf",
    chunk_size=100,
    overlap=20
)

print("\nDOCUMENT PROCESSING SUCCESSFUL!")
print("--------------------------------")

print("Document:", result["document_name"])
print("File Type:", result["file_type"])
print("Total Chunks:", result["total_chunks"])

print("\nGENERATED CHUNKS")
print("--------------------------------")

for chunk in result["chunks"]:

    print("\nChunk ID:", chunk["chunk_id"])
    print("Page:", chunk["page"])
    print("Text:", chunk["text"])