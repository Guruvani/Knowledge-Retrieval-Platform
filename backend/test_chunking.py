from app.ingestion.text_processor import (
    clean_text,
    split_into_chunks
)

sample_text = """
Database Management System is software used to manage data.
Normalization reduces data redundancy in relational databases.
SQL is used to communicate with databases.
Primary keys uniquely identify records in a table.
Foreign keys establish relationships between tables.
"""

cleaned_text = clean_text(sample_text)

chunks = split_into_chunks(
    cleaned_text,
    chunk_size=50,
    overlap=10
)

print("\nTOTAL CHUNKS:", len(chunks))

for index, chunk in enumerate(chunks, start=1):

    print(f"\nCHUNK {index}:")
    print(chunk)

    print("Length:", len(chunk))