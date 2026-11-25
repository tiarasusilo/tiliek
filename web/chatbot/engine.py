import json
import re
import sqlite3
from pathlib import Path

from .context_builder import (
    search_relevant_articles,
    build_news_context
)
from .ai_handler import generate_news_analysis


# ==================================================
# CONFIGURATION
# ==================================================

BASE_DIR = Path(__file__).resolve().parents[2]
DATABASE = BASE_DIR / "database" / "tiliek.db"
INTENTS_FILE = Path(__file__).resolve().parent / "intents.json"


# ==================================================
# LOAD INTENTS
# ==================================================

def load_intents():
    with open(INTENTS_FILE, "r", encoding="utf-8") as file:
        data = json.load(file)

    return data.get("intents", [])


# ==================================================
# DATABASE CONNECTION
# ==================================================

def get_connection():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


# ==================================================
# TEXT PROCESSING
# ==================================================

STOPWORDS = {
    "apa", "ada", "yang", "di", "ke", "dari", "dan",
    "tentang", "mengenai", "untuk", "dengan", "ini",
    "itu", "saya", "aku", "ingin", "tolong", "carikan",
    "cari", "berita", "tampilkan", "dong", "ya",
    "berapa", "jumlah", "total", "the",
    "bagaimana", "perkembangan", "isu", "analisis",
    "jelaskan", "terjadi", "saat", "sekarang",
    "terkait", "dalam", "pada", "apakah",
    "mengapa", "kenapa", "dampak", "pengaruh",
    "terhadap", "kondisi", "bandingkan",
    "perbandingan", "bedah", "maksud", "bisa",
    "disimpulkan", "berikan", "jelaskanlah"
}


def normalize_text(text):
    text = text.lower().strip()
    text = re.sub(r"[^\w\s]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text


def recognize_intent(message):
    normalized = normalize_text(message)
    intents = load_intents()

    # Cocokkan pola terpanjang terlebih dahulu
    sorted_intents = sorted(
        intents,
        key=lambda item: max(
            [len(pattern) for pattern in item.get("patterns", [])],
            default=0
        ),
        reverse=True
    )

    for intent in sorted_intents:
        for pattern in intent.get("patterns", []):
            normalized_pattern = normalize_text(pattern)

            if normalized_pattern and normalized_pattern in normalized:
                return intent

    return next(
        (item for item in intents if item["tag"] == "fallback"),
        None
    )


def extract_keywords(message, intent):
    normalized = normalize_text(message)

    # Hilangkan pola intent dari pertanyaan
    for pattern in intent.get("patterns", []):
        normalized_pattern = normalize_text(pattern)

        if normalized_pattern:
            normalized = normalized.replace(
                normalized_pattern, " "
            )

    words = normalized.split()

    keywords = [
        word for word in words
        if word not in STOPWORDS and len(word) > 1
    ]

    return list(dict.fromkeys(keywords))


# ==================================================
# FORMAT NEWS
# ==================================================

def format_news(rows):
    results = []

    for row in rows:
        results.append({
            "id": row["id"],
            "judul": row["judul"],
            "sumber": row["sumber"],
            "tanggal_terbit": row["tanggal_terbit"],
            "ringkasan": row["ringkasan"],
            "url": row["url"],
            "topik": row["nama_topik"] or "Belum dikategorikan",
            "sentimen": row["label_sentimen"] or "Belum dianalisis"
        })

    return results


# ==================================================
# DATABASE QUERIES
# ==================================================

def get_total_news():
    with get_connection() as connection:
        total = connection.execute("""
            SELECT COUNT(*) FROM berita
        """).fetchone()[0]

    return total


def get_latest_news(limit=5):
    with get_connection() as connection:
        rows = connection.execute("""
            SELECT
                b.id,
                b.judul,
                b.sumber,
                b.tanggal_terbit,
                b.ringkasan,
                b.url,
                t.nama_topik,
                hs.label_sentimen

            FROM berita b

            LEFT JOIN hasil_clustering hc
                ON hc.berita_id = b.id

            LEFT JOIN topik t
                ON t.id = hc.topik_id

            LEFT JOIN hasil_sentimen hs
                ON hs.berita_id = b.id

            ORDER BY b.created_at DESC
            LIMIT ?
        """, (limit,)).fetchall()

    return format_news(rows)


def search_news(keywords, sentiment=None, limit=5):
    if not keywords:
        return []

    conditions = []
    parameters = []

    for keyword in keywords:
        conditions.append("""
            (
                b.judul LIKE ?
                OR b.ringkasan LIKE ?
                OR b.isi_berita LIKE ?
                OR t.nama_topik LIKE ?
                OR t.kata_kunci LIKE ?
            )
        """)

        search_term = f"%{keyword}%"

        parameters.extend([
            search_term,
            search_term,
            search_term,
            search_term,
            search_term
        ])

    if sentiment:
        conditions.append("LOWER(hs.label_sentimen) = ?")
        parameters.append(sentiment.lower())

    where_clause = " AND ".join(conditions)

    query = f"""
        SELECT
            b.id,
            b.judul,
            b.sumber,
            b.tanggal_terbit,
            b.ringkasan,
            b.url,
            t.nama_topik,
            hs.label_sentimen

        FROM berita b

        LEFT JOIN hasil_clustering hc
            ON hc.berita_id = b.id

        LEFT JOIN topik t
            ON t.id = hc.topik_id

        LEFT JOIN hasil_sentimen hs
            ON hs.berita_id = b.id

        WHERE {where_clause}

        ORDER BY b.created_at DESC
        LIMIT ?
    """

    parameters.append(limit)

    with get_connection() as connection:
        rows = connection.execute(
            query, parameters
        ).fetchall()

    return format_news(rows)


def get_article_detail(news_id):
    """
    Mengambil detail dan isi berita berdasarkan ID.
    """

    with get_connection() as connection:
        row = connection.execute("""
            SELECT
                b.id,
                b.judul,
                b.sumber,
                b.tanggal_terbit,
                b.ringkasan,
                b.isi_berita,
                b.status_isi,
                b.url,

                (
                    SELECT t.nama_topik
                    FROM hasil_clustering hc
                    JOIN topik t ON t.id = hc.topik_id
                    WHERE hc.berita_id = b.id
                    ORDER BY hc.processed_at DESC
                    LIMIT 1
                ) AS nama_topik,

                (
                    SELECT hs.label_sentimen
                    FROM hasil_sentimen hs
                    WHERE hs.berita_id = b.id
                    ORDER BY hs.processed_at DESC
                    LIMIT 1
                ) AS label_sentimen

            FROM berita b
            WHERE b.id = ?
            LIMIT 1
        """, (news_id,)).fetchone()

    return dict(row) if row else None


def get_top_topics(limit=5):
    with get_connection() as connection:
        rows = connection.execute("""
            SELECT
                t.nama_topik,
                COUNT(DISTINCT hc.berita_id) AS jumlah

            FROM topik t

            JOIN hasil_clustering hc
                ON hc.topik_id = t.id

            WHERE t.aktif = 1

            GROUP BY t.id, t.nama_topik
            ORDER BY jumlah DESC
            LIMIT ?
        """, (limit,)).fetchall()

    return [
        {
            "nama_topik": row["nama_topik"],
            "jumlah": row["jumlah"]
        }
        for row in rows
    ]


# ==================================================
# AI NEWS / ISSUE ANALYSIS
# ==================================================

def analyze_news(message, intent):
    """
    Mencari berita relevan dari database,
    menyusun konteks, kemudian meminta Gemini
    melakukan analisis berdasarkan berita tersebut.
    """

    keywords = extract_keywords(message, intent)

    if not keywords:
        return {
            "intent": intent["tag"],
            "response": "Isu atau topik apa yang ingin kamu analisis?",
            "news": [],
            "topics": []
        }

    # Cari berita relevan
    articles = search_relevant_articles(
        keywords,
        limit=5
    )

    # Susun konteks berita
    contexts = build_news_context(articles)

    if not contexts:
        return {
            "intent": intent["tag"],
            "response": (
                "Maaf, saya belum menemukan berita yang cukup "
                "relevan untuk dianalisis. Coba gunakan kata kunci lain."
            ),
            "news": [],
            "topics": []
        }

    # Analisis menggunakan Gemini
    response = generate_news_analysis(
        message,
        contexts
    )

    # Data berita untuk ditampilkan di website
    news = [
        {
            "id": article["id"],
            "judul": article["judul"],
            "sumber": article["sumber"],
            "tanggal_terbit": article["tanggal"],
            "ringkasan": article["isi"][:300],
            "url": article["url"],
            "topik": article["topik"],
            "sentimen": article["sentimen"]
        }
        for article in contexts
    ]

    return {
        "intent": intent["tag"],
        "response": response,
        "news": news,
        "topics": []
    }


# ==================================================
# CHATBOT RESPONSE ENGINE
# ==================================================

def process_message(message):

    if not message or not message.strip():
        return {
            "intent": None,
            "response": "Silakan tuliskan pertanyaan yang ingin kamu cari.",
            "news": [],
            "topics": []
        }

    intent = recognize_intent(message)

    if not intent:
        return {
            "intent": "fallback",
            "response": "Maaf, saya belum memahami pertanyaan tersebut.",
            "news": [],
            "topics": []
        }

    tag = intent["tag"]

    # ----------------------------------------------
    # STATIC RESPONSE
    # ----------------------------------------------

    if intent.get("type") == "static":
        responses = intent.get("responses", [])

        return {
            "intent": tag,
            "response": responses[0] if responses else "",
            "news": [],
            "topics": []
        }

    # ----------------------------------------------
    # TOTAL NEWS
    # ----------------------------------------------

    if tag == "jumlah_berita":
        total = get_total_news()

        return {
            "intent": tag,
            "response": (
                f"Saat ini terdapat {total:,} berita "
                "yang tersimpan dalam database TILIEK."
            ),
            "news": [],
            "topics": []
        }

    # ----------------------------------------------
    # LATEST NEWS
    # ----------------------------------------------

    if tag == "berita_terbaru":
        news = get_latest_news()

        return {
            "intent": tag,
            "response": (
                f"Saya menemukan {len(news)} berita "
                "terbaru yang tersimpan di TILIEK."
                if news else "Belum ada berita yang ditemukan."
            ),
            "news": news,
            "topics": []
        }

    # ----------------------------------------------
    # TOPIC STATISTICS
    # ----------------------------------------------

    if tag == "topik_terbanyak":
        topics = get_top_topics()

        return {
            "intent": tag,
            "response": (
                "Berikut topik dengan jumlah berita terbanyak "
                "berdasarkan data TILIEK."
                if topics else "Belum ada data topik yang tersedia."
            ),
            "news": [],
            "topics": topics
        }

    # ----------------------------------------------
    # AI NEWS / ISSUE ANALYSIS
    # ----------------------------------------------

    if tag in [
        "analisis_berita",
        "analisis_isu",
        "perbandingan_berita"
    ]:
        return analyze_news(message, intent)

    # ----------------------------------------------
    # SEARCH NEWS / SENTIMENT
    # ----------------------------------------------

    if tag in ["cari_berita", "sentimen_berita"]:
        keywords = extract_keywords(message, intent)

        normalized = normalize_text(message)

        sentiment = None

        if tag == "sentimen_berita":
            if "negatif" in normalized:
                sentiment = "negatif"
            elif "positif" in normalized:
                sentiment = "positif"
            elif "netral" in normalized:
                sentiment = "netral"

        if not keywords:
            return {
                "intent": tag,
                "response": "Topik atau kata kunci apa yang ingin kamu cari?",
                "news": [],
                "topics": []
            }

        news = search_news(
            keywords,
            sentiment=sentiment
        )

        if not news:
            response = (
                "Maaf, saya belum menemukan berita yang sesuai "
                "dengan kata kunci tersebut."
            )
        else:
            response = (
                f"Saya menemukan {len(news)} berita "
                "yang sesuai dengan pencarianmu."
            )

        return {
            "intent": tag,
            "response": response,
            "news": news,
            "topics": []
        }

    # ----------------------------------------------
    # FALLBACK
    # ----------------------------------------------

    responses = intent.get("responses", [])

    return {
        "intent": "fallback",
        "response": (
            responses[0] if responses
            else "Maaf, saya belum memahami pertanyaan tersebut."
        ),
        "news": [],
        "topics": []
    }
