import pdfplumber
from PIL import Image
import pytesseract
import os


pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

def extract_text_and_images(pdf_path: str) -> str:
    full_text = ""
    with pdfplumber.open(pdf_path) as pdf:
        for i, page in enumerate(pdf.pages):
            text = page.extract_text()
            if text:
                full_text += text + "\n"

            try:
                page_image = page.to_image(resolution=300).original
                ocr_text = pytesseract.image_to_string(page_image, lang='eng+rus')
                if ocr_text.strip():
                    full_text += f"\n[OCR page {i+1}]:\n{ocr_text}\n"
            except Exception as e:
                full_text += f"\n[OCR Error page {i+1}]: {e}\n"

    return full_text


def load_all_pdfs(directory="pdfs"):
    all_text = ""
    for filename in os.listdir(directory):
        if filename.endswith(".pdf"):
            path = os.path.join(directory, filename)
            print(f" Обрабатываю: {filename}")
            file_text = extract_text_and_images(path)
            all_text += f"\n\n--- Из {filename} ---\n{file_text}"
    return all_text
