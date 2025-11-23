import os
import pdfplumber
import pytesseract
from fastapi import FastAPI, UploadFile, File
from fastapi.responses import JSONResponse
from PIL import Image
import io

app = FastAPI()

# Make sure staging_db exists
os.makedirs("staging_db", exist_ok=True)


# -----------------------------------------
# Helper: extract text from PDF
# -----------------------------------------
def extract_data_from_pdf(file_path):


    extracted_text = ""

    # 1) Try pdfplumber (works for digital PDFs)
    try:
        with pdfplumber.open(file_path) as pdf:
            for page in pdf.pages:
                extracted_text += (page.extract_text() or "") + "\n"
    except:
        pass

    # 2) If no text → fallback to OCR (for scanned PDFs)
    if len(extracted_text.strip()) < 10:
        from pdf2image import convert_from_path

        pages = convert_from_path(file_path, dpi=200)

        for page_img in pages:
            extracted_text += pytesseract.image_to_string(page_img) + "\n"

    return extracted_text.strip()


# -----------------------------------------
# API ENDPOINT: UPLOAD PDF
# -----------------------------------------
@app.post("/upload")
async def upload_pdf(file: UploadFile = File(...)):

    # Save uploaded file
    file_location = f"staging_db/{file.filename}"
    with open(file_location, "wb") as f:
        f.write(await file.read())

    # Extract text
    extracted_text = extract_data_from_pdf(file_location)

    # Save raw output
    raw_output_path = f"staging_db/{file.filename}_raw.txt"
    with open(raw_output_path, "w", encoding="utf-8") as f:
        f.write(extracted_text)

    return JSONResponse({
        "filename": file.filename,
        "saved_to": raw_output_path,
        "status": "extraction complete"
    })
