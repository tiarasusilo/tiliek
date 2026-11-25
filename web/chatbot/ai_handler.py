import os
from pathlib import Path

from dotenv import load_dotenv
from google import genai


# Memuat konfigurasi dari .env
BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")

API_KEY = os.getenv("GEMINI_API_KEY")
MODEL = os.getenv("GEMINI_MODEL")

if not API_KEY:
    raise ValueError("GEMINI_API_KEY tidak ditemukan di file .env")

if not MODEL:
    raise ValueError("GEMINI_MODEL tidak ditemukan di file .env")

client = genai.Client(api_key=API_KEY)


def generate_news_analysis(question, news_context):
    """
    Menghasilkan analisis berdasarkan konteks berita
    yang diperoleh dari database TILIEK.
    """

    if not news_context:
        return (
            "Maaf, saya belum menemukan berita yang cukup relevan "
            "untuk menganalisis pertanyaan tersebut."
        )

    context_text = ""

    for i, article in enumerate(news_context, start=1):
        context_text += f"""
BERITA {i}
ID: {article.get('id')}
Judul: {article.get('judul')}
Sumber: {article.get('sumber')}
Tanggal: {article.get('tanggal')}
Topik: {article.get('topik')}
Sentimen: {article.get('sentimen')}

Isi berita:
{article.get('isi')}
----------------------------------------
"""

    prompt = f"""
Kamu adalah Tanya Tiliek, chatbot analisis isu publik
yang menjadi bagian dari website TILIEK.

Tugasmu adalah membantu pengguna memahami berita dan
perkembangan isu publik berdasarkan data berita yang tersedia.

ATURAN:
1. Gunakan konteks berita yang diberikan sebagai sumber utama.
2. Jangan mengarang fakta, angka, tanggal, atau peristiwa.
3. Bedakan fakta dalam berita dengan hasil interpretasi atau analisis.
4. Jika informasi tidak tersedia dalam konteks, katakan dengan jujur.
5. Jika terdapat beberapa berita, bandingkan informasi yang relevan.
6. Gunakan bahasa Indonesia yang jelas, natural, dan mudah dipahami.
7. Berikan analisis yang objektif dan tidak memihak.
8. Jangan menganggap sentimen berita sebagai bukti kebenaran suatu peristiwa.

PERTANYAAN PENGGUNA:
{question}

KONTEKS BERITA DARI DATABASE TILIEK:
{context_text}

Berikan jawaban yang relevan, terstruktur, dan berdasarkan
informasi berita yang tersedia.
"""

    try:
        response = client.models.generate_content(
            model=MODEL,
            contents=prompt
        )

        if response.text:
            return response.text.strip()

        return "Maaf, Gemini belum dapat menghasilkan jawaban."

    except Exception as error:
        print(f"Gemini API Error: {error}")
        return (
            "Maaf, sedang terjadi kendala saat memproses analisis. "
            "Silakan coba beberapa saat lagi."
        )
