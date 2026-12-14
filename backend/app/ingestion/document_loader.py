from pathlib import Path

import pymupdf
#import fitz  # PyMuPDF
import pandas as pd

from docx import Document


def load_pdf(file_path):
    """Extract text from every page of a PDF."""

    extracted_data = []

   # pdf = fitz.open(file_path)
    pdf = pymupdf.open(file_path)
    try:
        for page_number, page in enumerate(pdf, start=1):

            text = page.get_text("text").strip()

            if text:
                extracted_data.append({
                    "text": text,
                    "page": page_number,
                    "section": None
                })

    finally:
        pdf.close()

    return extracted_data


def load_docx(file_path):
    """Extract paragraphs and tables from a DOCX file."""

    document = Document(file_path)

    extracted_text = []

    # Extract paragraphs
    for paragraph in document.paragraphs:

        text = paragraph.text.strip()

        if text:
            extracted_text.append(text)

    # Extract tables
    for table in document.tables:

        for row in table.rows:

            row_data = [
                cell.text.strip()
                for cell in row.cells
            ]

            row_text = " | ".join(row_data)

            if row_text.strip():
                extracted_text.append(row_text)

    if not extracted_text:
        return []

    return [{
        "text": "\n".join(extracted_text),
        "page": None,
        "section": None
    }]


def load_txt(file_path):
    """Extract text from a TXT file."""

    text = Path(file_path).read_text(
        encoding="utf-8-sig",
        errors="replace"
    ).strip()

    if not text:
        return []

    return [{
        "text": text,
        "page": None,
        "section": None
    }]


def load_csv(file_path):
    """Extract CSV data and convert rows into readable text."""

    dataframe = pd.read_csv(
        file_path,
        encoding="utf-8-sig",
        keep_default_na=False
    )

    extracted_data = []

    for index, row in dataframe.iterrows():

        row_text = " | ".join(
            f"{column}: {value}"
            for column, value in row.items()
        )

        if row_text.strip():
            extracted_data.append({
                "text": row_text,
                "page": None,
                "section": f"Row {index + 1}"
            })

    return extracted_data


def load_document(file_path):
    """
    Main document loader.

    Supports PDF, DOCX, TXT and CSV files.
    """

    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(
            f"Document not found: {file_path}"
        )

    if not path.is_file():
        raise ValueError("The provided path is not a file.")

    extension = path.suffix.lower()

    if extension == ".pdf":
        extracted_data = load_pdf(path)

    elif extension == ".docx":
        extracted_data = load_docx(path)

    elif extension == ".txt":
        extracted_data = load_txt(path)

    elif extension == ".csv":
        extracted_data = load_csv(path)

    else:
        raise ValueError(
            f"Unsupported file format: {extension}"
        )

    return {
        "document_name": path.name,
        "file_type": extension.replace(".", ""),
        "total_chunks": len(extracted_data),
        "content": extracted_data
    }
