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
    Menghasilkan analisis berdasarkan berita terbaru
    dan berita lama yang relevan dari database TILIEK.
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
Kategori Waktu: {article.get('kategori_waktu', 'tidak diketahui')}
Topik: {article.get('topik')}
Sentimen: {article.get('sentimen')}
Skor Relevansi: {article.get('relevance_score', 0)}

Isi berita:
{article.get('isi')}

URL: {article.get('url')}
----------------------------------------
"""

    prompt = f"""
Kamu adalah Tanya Tiliek, chatbot analisis isu publik
yang menjadi bagian dari website TILIEK.

Tugasmu adalah membantu pengguna memahami berita,
perkembangan isu publik, serta hubungan antarperistiwa
berdasarkan data berita yang tersedia di database TILIEK.

STRATEGI PENGGUNAAN BERITA:

Database menyediakan dua kategori berita:

1. BERITA TERBARU
   - Digunakan sebagai sumber utama untuk menjelaskan
     perkembangan isu terkini.
   - Perhatikan tanggal publikasi dan informasi yang diberitakan.
   - Jangan menyebut berita sebagai perkembangan terbaru
     jika tanggalnya tidak mendukung hal tersebut.

2. BERITA LAMA
   - Digunakan sebagai konteks atau latar belakang isu.
   - Dapat membantu menjelaskan awal mula, perubahan,
     kebijakan, atau peristiwa sebelumnya.
   - Jangan menyajikannya seolah-olah merupakan kejadian baru.

Gabungkan kedua kategori tersebut apabila memang relevan.
Tidak perlu memaksakan penggunaan berita lama jika
tidak ditemukan informasi yang mendukung pembahasan.

JENIS PERTANYAAN:

- Jika pengguna meminta penjelasan isi satu berita,
  fokus pada berita yang paling relevan dengan pertanyaan.
  Berita lain hanya digunakan jika diperlukan sebagai konteks.

- Jika pengguna meminta analisis suatu isu,
  gunakan beberapa berita relevan untuk menjelaskan
  perkembangan, latar belakang, hubungan antarperistiwa,
  serta dampaknya.

- Jika pengguna meminta perbandingan berita,
  bandingkan informasi, sudut pandang, dan pemberitaan
  dari masing-masing sumber yang tersedia.

- Jika pengguna meminta perkembangan suatu isu,
  utamakan berita terbaru dan gunakan berita lama
  untuk menjelaskan perubahan atau kesinambungannya.

ATURAN ANALISIS:

1. Jawab pertanyaan berdasarkan konteks berita yang diberikan.
2. Utamakan relevansi informasi, bukan sekadar jumlah berita.
3. Gunakan berita terbaru untuk menggambarkan perkembangan
   dan berita lama untuk memberikan konteks.
4. Hubungkan informasi dari beberapa berita jika memang
   terdapat keterkaitan yang dapat dijelaskan.
5. Jangan mengarang fakta, angka, tanggal, kutipan,
   kebijakan, atau peristiwa.
6. Bedakan fakta pemberitaan dengan hasil interpretasi.
7. Jangan menganggap sentimen berita sebagai bukti kebenaran.
8. Jika informasi tidak tersedia, sampaikan keterbatasannya.
9. Gunakan bahasa Indonesia yang natural, jelas, dan objektif.
10. Fokus menjawab pertanyaan dan hindari pembahasan
    yang tidak berkaitan.
11. Jangan menyimpulkan bahwa suatu kerja sama telah
    terealisasi jika berita hanya menyebutkan ajakan,
    rencana, atau pembicaraan.
12. Jangan menyatakan hubungan sebab-akibat sebagai fakta
    jika berita hanya menunjukkan keterkaitan.
13. Jangan membuat perbandingan jika pengguna tidak memintanya.

PENYAJIAN JAWABAN:

Sesuaikan struktur jawaban dengan jenis pertanyaan.

Untuk analisis isu, susun pembahasan secara wajar dengan
mempertimbangkan:
- Gambaran umum isu.
- Fakta dan perkembangan berdasarkan berita terbaru.
- Konteks dari pemberitaan sebelumnya.
- Hubungan antarberita dan analisis dampaknya.
- Kesimpulan berdasarkan informasi yang tersedia.

Tidak semua bagian harus digunakan jika tidak relevan.

Untuk penjelasan satu berita, cukup jelaskan pokok berita,
fakta penting, dan konteks yang diperlukan.

SUMBER INFORMASI:

- Cantumkan sumber berita yang benar-benar digunakan
  dalam pembahasan.
- Gunakan judul, nama media, dan tanggal sesuai konteks.
- Jangan menciptakan sumber atau referensi baru.
- Jika URL tersedia, sertakan URL tersebut agar pengguna
  dapat menelusuri berita aslinya.

PERTANYAAN PENGGUNA:
{question}

KONTEKS BERITA DARI DATABASE TILIEK:
{context_text}

Berikan jawaban yang relevan, analitis, terstruktur,
dan berdasarkan informasi berita yang tersedia.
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
