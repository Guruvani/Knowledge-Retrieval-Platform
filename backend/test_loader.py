from app.ingestion.document_loader import load_document


file_path = "sample_documents/test_document.docx"
#file_path = "sample_documents/test_document.pdf"
#file_path = "sample_documents/test_document.csv"
#file_path = "sample_documents/test_document.txt"

try:
    result = load_document(file_path)

    print("\nDOCUMENT LOADED SUCCESSFULLY!")
    print("--------------------------------")

    print("Document Name:", result["document_name"])
    print("File Type:", result["file_type"])
    print("Total Extraction Records:", result["total_chunks"])

    print("\nEXTRACTED CONTENT:")
    print("--------------------------------")

    for item in result["content"]:
        print(item["text"])
        print("Page:", item["page"])
        print("Section:", item["section"])

except Exception as error:
    print("ERROR:", error)