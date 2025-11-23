from extraction import extract_from_pdf, extract_from_excel

# ----------------------------------------------------
# Test PDF extraction
# ----------------------------------------------------
print("\n🔍 Testing PDF Extraction (typed)...")
pdf_result = extract_from_pdf("synthetic_docs/typed_report.pdf")
print(pdf_result["raw_text"])
print("Tables:", pdf_result["tables"])

print("\n🔍 Testing PDF Extraction (scanned/OCR)...")
pdf_result = extract_from_pdf("synthetic_docs/scanned_report.pdf")
print(pdf_result["raw_text"])
print("Tables:", pdf_result["tables"])

# ----------------------------------------------------
# Test Excel extraction
# ----------------------------------------------------
print("\n🔍 Testing Excel Extraction...")
excel_df = extract_from_excel("synthetic_docs/sample_data.xlsx")
print(excel_df)
