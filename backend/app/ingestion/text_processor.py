# import re


# def clean_text(text):
#     """
#     Clean extracted document text.
#     """

#     if not text:
#         return ""

#     # Remove unnecessary spaces
#     text = re.sub(r"[ \t]+", " ", text)

#     # Replace multiple newlines with a single newline
#     text = re.sub(r"\n\s*\n+", "\n\n", text)

#     # Remove spaces at the beginning and end
#     text = text.strip()

#     return text

import re


def clean_text(text):
    """
    Clean extracted document text.
    """

    if not text:
        return ""

    # Remove unnecessary spaces and tabs
    text = re.sub(r"[ \t]+", " ", text)

    # Remove spaces at the beginning of each line
    text = re.sub(r" *\n *", "\n", text)

    # Replace multiple newlines with a single blank line
    text = re.sub(r"\n{3,}", "\n\n", text)

    # Remove spaces at the beginning and end
    text = text.strip()

    return text


def split_into_chunks(text, chunk_size=500, overlap=100):
    """
    Split cleaned text into smaller overlapping chunks.
    """

    if not text:
        return []

    if chunk_size <= 0:
        raise ValueError("Chunk size must be greater than zero.")

    if overlap < 0 or overlap >= chunk_size:
        raise ValueError(
            "Overlap must be non-negative and smaller than chunk size."
        )

    words = text.split()

    chunks = []
    current_chunk = []
    current_length = 0

    for word in words:

        word_length = len(word)

        # Add one character for the space between words
        additional_length = word_length + (1 if current_chunk else 0)

        if current_length + additional_length <= chunk_size:

            current_chunk.append(word)
            current_length += additional_length

        else:

            if current_chunk:
                chunks.append(" ".join(current_chunk))

            # Prepare overlapping words for the next chunk
            overlap_words = []
            overlap_length = 0

            for previous_word in reversed(current_chunk):

                additional = len(previous_word) + (
                    1 if overlap_words else 0
                )

                if overlap_length + additional > overlap:
                    break

                overlap_words.insert(0, previous_word)
                overlap_length += additional

            current_chunk = overlap_words
            current_length = overlap_length

            # If a single word/URL is longer than chunk_size, split it into pieces that fit
            if len(word) > chunk_size:
                step = max(1, chunk_size - (1 if current_chunk else 0))
                for idx in range(0, len(word), step):
                    part = word[idx : idx + step]
                    add_len = len(part) + (1 if current_chunk else 0)
                    if current_chunk and current_length + add_len > chunk_size:
                        chunks.append(" ".join(current_chunk))
                        current_chunk = []
                        current_length = 0
                        add_len = len(part)
                    current_chunk.append(part)
                    current_length += len(part) + (1 if len(current_chunk) > 1 else 0)
                continue

            # If adding this word exceeds chunk_size, start a new chunk cleanly
            if current_chunk and current_length + len(word) + 1 > chunk_size:
                chunks.append(" ".join(current_chunk))
                current_chunk = []
                current_length = 0

            if current_chunk:
                current_chunk.append(word)
                current_length += len(word) + 1
            else:
                current_chunk.append(word)
                current_length = len(word)

    if current_chunk:
        chunks.append(" ".join(current_chunk))

    return chunks