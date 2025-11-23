import pdfplumber
import pytesseract
import pandas as pd
from PIL import Image
import tempfile
import os

# ----------------------------------------------------
# 1. Extract data from Excel
# ----------------------------------------------------
def extract_from_excel(file_path):
    """
    Reads an Excel file and returns a pandas DataFrame.
    """
    try:
        df = pd.read_excel(file_path)
        return df
    except Exception as e:
        print(f"[ERROR] Excel extraction failed: {e}")
        return None


# ----------------------------------------------------
# Helper: Convert PDF page to image for OCR
# ----------------------------------------------------
def pdf_page_to_image(pdf_page):
    """
    Convert a pdfplumber page to a PIL Image for OCR.
    """
    try:
        pil_image = pdf_page.to_image(resolution=300).original
        return pil_image
    except Exception as e:
        print(f"[ERROR] Could not convert PDF page to image: {e}")
        return None


# ----------------------------------------------------
# 2. Extract data from PDF (text + tables + OCR fallback)
# ----------------------------------------------------
def extract_from_pdf(file_path):
    """
    Extracts raw text and tables from a PDF.
    - First tries normal text extraction using pdfplumber.
    - If very little text is found, fallback to OCR with Tesseract.
    """
    all_text = ""
    all_tables = []

    try:
        with pdfplumber.open(file_path) as pdf:

            for page_number, page in enumerate(pdf.pages, start=1):

                # ---- Extract text normally ----
                text = page.extract_text() or ""
                all_text += f"\n--- Page {page_number} (text) ---\n{text}"

                # ---- Extract tables normally ----
                tables = page.extract_tables()
                if tables:
                    all_tables.extend(tables)

                # ---- If text is too small → scanned PDF → OCR ----
                if len(text.strip()) < 20:
                    img = pdf_page_to_image(page)
                    if img is not None:
                        ocr_text = pytesseract.image_to_string(img)
                        all_text += f"\n--- Page {page_number} (OCR) ---\n{ocr_text}"

        return {
            "raw_text": all_text,
            "tables": all_tables
        }

    except Exception as e:
        print(f"[ERROR] PDF extraction failed: {e}")
        return None
