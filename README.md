# TILIEK

A web-based platform for monitoring and analyzing news issues.

## About

TILIEK merupakan proyek pengembangan platform berbasis web yang berfokus pada pemantauan dan analisis isu pemberitaan di Indonesia.

Proyek ini dikembangkan untuk mengumpulkan data berita dari berbagai sumber media daring dan mengolahnya menjadi informasi yang dapat membantu memahami perkembangan isu serta tren pemberitaan.

## Current Development

Pengembangan TILIEK dilakukan secara bertahap. Beberapa bagian yang sedang dan akan dikembangkan meliputi:

- Pengumpulan berita melalui RSS Feed.
- Penyimpanan data berita.
- Text preprocessing.
- Analisis sentimen.
- Pengelompokan berita berdasarkan topik.
- Visualisasi hasil analisis.

## Data Sources

Sumber berita yang saat ini digunakan dalam proses pengumpulan data:

- Detik
- CNN Indonesia
- Republika

## Technology

Teknologi yang digunakan dalam pengembangan proyek:

- Python
- Flask
- SQLite
- Feedparser
- BeautifulSoup
- Scikit-learn
- Transformers
- Google Gemini API

## Installation & Usage

### 1. Clone Repository

```bash
git clone <repository-url>
cd TILIEK
```

### 2. Create Virtual Environment

```bash
python -m venv venv
```

### 3. Activate Virtual Environment

**Windows:**

```bash
venv\Scripts\activate
```

### 4. Install Dependencies

```bash
pip install -r requirements.txt
```

### 5. Configure Environment Variables

Buat file `.env` di direktori utama proyek, kemudian tambahkan konfigurasi berikut:

```env
GEMINI_API_KEY=your_api_key
GEMINI_MODEL=gemini-3.1-flash-lite
```

Ganti `your_api_key` dengan API key Gemini milik sendiri.

### 6. Initialize SQLite Database

```bash
python database/db.py
```

### 7. Run the Application

```bash
python web/app.py
```

Buka aplikasi melalui browser:

```text
http://127.0.0.1:5000
```

Untuk menghentikan aplikasi, tekan `CTRL + C` pada terminal.

## Project Status

**Status: In Development**

Proyek masih berada dalam tahap pengembangan. Struktur sistem, fitur, dan teknologi yang digunakan dapat mengalami penyesuaian seiring proses pengembangan.