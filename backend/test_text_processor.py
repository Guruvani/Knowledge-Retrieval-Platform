from app.ingestion.text_processor import clean_text


sample_text = """
    Database Management System


    Normalization    is used to reduce
    data redundancy.


"""

cleaned_text = clean_text(sample_text)

print("ORIGINAL TEXT:")
print(repr(sample_text))

print("\nCLEANED TEXT:")
print(repr(cleaned_text))