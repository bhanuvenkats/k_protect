"""
csv_detect_csv_metadata.py

Provides robust detection of encoding, delimiter, and header row for CSV files.
Uses multiple strategies and cross-validation for high accuracy.

Functions:
- detect_csv_metadata(file: UploadFile) -> Dict[str, Any]
"""

import io
import chardet
try:
    import charset_normalizer
except ImportError:
    charset_normalizer = None
import csv
import pandas as pd
import logging

logger = logging.getLogger("csv_detect_csv_metadata")

COMMON_DELIMITERS = [
    ",", ";", "\t", "|", ":", " ", "^", "~", "||", ".", "-", "/", "\\", "#", "@", "!", "$", "%", "&", "*", "+", "=", '"', "'"
]

def detect_encoding(sample_bytes: bytes) -> dict:
    """
    Detect encoding using chardet and charset_normalizer (if available).
    Returns dict with 'encoding', 'confidence', and 'alternatives'.
    """
    results = []
    # Chardet detection
    chardet_result = chardet.detect(sample_bytes)
    results.append(("chardet", chardet_result.get("encoding"), chardet_result.get("confidence")))
    # Charset-normalizer detection
    if charset_normalizer:
        try:
            cn_result = charset_normalizer.detect(sample_bytes)
            if cn_result and "encoding" in cn_result:
                results.append(("charset_normalizer", cn_result["encoding"], cn_result.get("confidence", None)))
        except Exception as e:
            logger.warning(f"charset_normalizer detection failed: {e}")
    # Aggregate results
    encodings = [r[1] for r in results if r[1]]
    encoding = encodings[0] if encodings else "utf-8"
    confidence = results[0][2] if results else None
    return {
        "encoding": encoding,
        "confidence": confidence,
        "alternatives": encodings
    }

def detect_delimiter(sample_text: str, extra_samples: list = None) -> dict:
    """
    Detect delimiter using csv.Sniffer, pandas, and manual frequency analysis.
    Returns dict with 'delimiter', 'alternatives', and 'confidence'.
    """
    alternatives = []
    delimiter = ","
    confidence = None
    sample_texts = [sample_text]
    if extra_samples:
        sample_texts.extend(extra_samples)
    # Try pandas automatic delimiter inference (Python 3.10+)
    try:
        df = pd.read_csv(io.StringIO(sample_text), sep=None, engine="python", nrows=10)
        inferred = df.columns.name
        if inferred and inferred not in alternatives:
            alternatives.append(inferred)
            delimiter = inferred
            confidence = "pandas"
    except Exception as e:
        logger.warning(f"pandas delimiter inference failed: {e}")
    # Try csv.Sniffer on all samples
    for text in sample_texts:
        try:
            sniffer = csv.Sniffer()
            dialect = sniffer.sniff(text, delimiters="".join(COMMON_DELIMITERS))
            if dialect.delimiter not in alternatives:
                alternatives.append(dialect.delimiter)
            delimiter = dialect.delimiter
            confidence = "sniffer"
        except Exception as e:
            logger.warning(f"csv.Sniffer failed: {e}")
    # Fallback: manual frequency analysis
    lines = []
    for text in sample_texts:
        lines.extend(text.splitlines())
    counts = {d: 0 for d in COMMON_DELIMITERS}
    for line in lines[:100]:
        for d in COMMON_DELIMITERS:
            counts[d] += line.count(d)
    sorted_counts = sorted(counts.items(), key=lambda x: x[1], reverse=True)
    if sorted_counts and sorted_counts[0][1] > 0:
        freq_delim = sorted_counts[0][0]
        if freq_delim not in alternatives:
            alternatives.append(freq_delim)
        delimiter = freq_delim
        if not confidence:
            confidence = "frequency"
    return {
        "delimiter": delimiter,
        "alternatives": alternatives,
        "confidence": confidence
    }

def detect_has_header(sample_text: str, delimiter: str, extra_samples: list = None) -> dict:
    """
    Detect if the first row is a header using csv.Sniffer, pandas, and pattern analysis.
    Returns dict with 'has_header', 'confidence'.
    """
    has_header = True
    confidence = None
    sample_texts = [sample_text]
    if extra_samples:
        sample_texts.extend(extra_samples)
    # Try csv.Sniffer on all samples
    for text in sample_texts:
        try:
            sniffer = csv.Sniffer()
            if sniffer.has_header(text):
                has_header = True
                confidence = "sniffer"
                break
        except Exception as e:
            logger.warning(f"csv.Sniffer.has_header failed: {e}")
    # Fallback: pandas uniqueness/typical header pattern
    try:
        df = pd.read_csv(io.StringIO(sample_text), sep=delimiter, nrows=5)
        first_row = df.iloc[0].tolist()
        # Heuristic: if all values are strings and unique, likely header
        if len(set(first_row)) == len(first_row) and all(isinstance(x, str) for x in first_row):
            has_header = True
            confidence = "pandas"
        else:
            has_header = False
            confidence = "pandas"
    except Exception as e2:
        logger.warning(f"pandas header detection failed: {e2}")
    return {
        "has_header": has_header,
        "confidence": confidence
    }

async def detect_csv_metadata(file) -> dict:
    """
    Detect encoding, delimiter, and header row from an UploadFile.
    Uses large sample and multiple strategies for accuracy.
    Samples from beginning and middle of file for robustness.
    Returns dict with detection results and confidence scores.
    """
    # Read a large sample (64KB) from start
    sample_bytes = await file.read(65536)
    # Try to sample from middle if file is large
    extra_samples = []
    try:
        file.file.seek(0, 2)  # Seek to end
        file_size = file.file.tell()
        if file_size > 131072:
            mid_pos = file_size // 2
            file.file.seek(mid_pos)
            mid_bytes = file.file.read(65536)
            if mid_bytes:
                try:
                    encoding_result = detect_encoding(mid_bytes)
                    mid_encoding = encoding_result["encoding"]
                    mid_text = mid_bytes.decode(mid_encoding, errors="replace")
                    extra_samples.append(mid_text)
                except Exception as e:
                    logger.warning(f"Middle sample decode failed: {e}")
        file.file.seek(0)  # Reset file pointer for further use
    except Exception as e:
        logger.warning(f"Middle sampling failed: {e}")

    # 1. Encoding detection
    encoding_result = detect_encoding(sample_bytes)
    encoding = encoding_result["encoding"]
    logger.info(f"Encoding detection: {encoding_result}")

    # 2. Decode sample for delimiter/header detection
    try:
        sample_text = sample_bytes.decode(encoding, errors="replace")
        logger.info(f"Sample decoded using encoding '{encoding}'")
    except Exception as e:
        logger.warning(f"Sample decode failed, using utf-8: {e}")
        sample_text = sample_bytes.decode("utf-8", errors="replace")

    # 3. Delimiter detection (use extra samples if available)
    delimiter_result = detect_delimiter(sample_text, extra_samples=extra_samples)
    delimiter = delimiter_result["delimiter"]
    logger.info(f"Delimiter detection: {delimiter_result}")

    # 4. Header row detection (use extra samples if available)
    header_result = detect_has_header(sample_text, delimiter, extra_samples=extra_samples)
    has_header = header_result["has_header"]
    logger.info(f"Header row detection: {header_result}")

    return {
        "encoding": encoding,
        "encoding_confidence": encoding_result.get("confidence"),
        "encoding_alternatives": encoding_result.get("alternatives"),
        "delimiter": delimiter,
        "delimiter_confidence": delimiter_result.get("confidence"),
        "delimiter_alternatives": delimiter_result.get("alternatives"),
        "has_header": has_header,
        "has_header_confidence": header_result.get("confidence")
    }
