import json
import re
from collections import Counter
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from .context_builder import (
    SHORT_KEYWORDS,
    get_connection,
    parse_date,
    search_relevant_articles,
    build_news_context
)
from .ai_handler import generate_news_analysis


# ==================================================
# CONFIGURATION
# ==================================================

INTENTS_FILE = Path(__file__).resolve().parent / "intents.json"


# ==================================================
# LOAD INTENTS
# ==================================================

@lru_cache(maxsize=1)
def load_intents():
    with open(INTENTS_FILE, "r", encoding="utf-8") as file:
        data = json.load(file)

    return data.get("intents", [])


# ==================================================
# TEXT PROCESSING
# ==================================================

STOPWORDS = {
    # kata tanya / kata umum
    "apa", "ada", "yang", "di", "ke", "dari", "dan",
    "tentang", "mengenai", "soal", "untuk", "dengan", "ini",
    "itu", "saya", "aku", "ingin", "tolong", "carikan",
    "cari", "berita", "pemberitaan", "tampilkan", "dong",
    "ya", "berapa", "jumlah", "total", "the",
    "bagaimana", "gimana", "perkembangan", "isu", "analisis",
    "jelaskan", "terjadi", "saat", "sekarang",
    "terkait", "dalam", "pada", "apakah",
    "mengapa", "kenapa", "dampak", "pengaruh",
    "terhadap", "kondisi", "bandingkan",
    "perbandingan", "bedah", "maksud", "bisa",
    "disimpulkan", "berikan", "jelaskanlah",
    # kata kerja / kata pola intent (supaya tidak jadi keyword pencarian)
    "isi", "bahas", "kaji", "ulas", "coba", "makna", "kesimpulan",
    "penyebab", "situasi", "keadaan", "perbedaan", "persamaan",
    "beda", "sentimen",
    # penanda waktu
    "hari", "kemarin", "kemaren", "minggu",
    "pekan", "bulan", "lalu", "terbaru", "terkini",
    "paling", "baru", "kini"
}

# Hanya dibuang pada intent sentimen_berita (di intent lain
# kata "negatif"/"positif" bisa menjadi bagian topik).
SENTIMENT_WORDS = {"positif", "negatif", "netral"}


def normalize_text(text):
    text = text.lower().strip()
    text = re.sub(r"[^\w\s]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text


@lru_cache(maxsize=1)
def _prepared_intents():
    """
    Menyiapkan pola intent (regex kata utuh), diurutkan dari
    pola terpanjang agar pola spesifik dicek lebih dulu.
    """

    prepared = []

    for intent in load_intents():
        patterns = [
            normalize_text(pattern)
            for pattern in intent.get("patterns", [])
        ]
        patterns = [pattern for pattern in patterns if pattern]

        regexes = [
            re.compile(rf"\b{re.escape(pattern)}\b")
            for pattern in patterns
        ]

        longest = max((len(pattern) for pattern in patterns), default=0)

        prepared.append((longest, intent, regexes))

    prepared.sort(key=lambda item: item[0], reverse=True)

    return prepared


def _intent_by_tag(tag):
    return next(
        (item for item in load_intents() if item["tag"] == tag),
        None
    )


def extract_keywords(message, intent=None):
    normalized = normalize_text(message)

    drop_sentiment = bool(intent) and intent.get("tag") == "sentimen_berita"

    keywords = []

    for word in normalized.split():
        if word in STOPWORDS:
            continue

        if len(word) < 3 and word not in SHORT_KEYWORDS:
            continue

        if drop_sentiment and word in SENTIMENT_WORDS:
            continue

        keywords.append(word)

    return list(dict.fromkeys(keywords))


def recognize_intent(message):
    normalized = normalize_text(message)

    # Cocokkan pola terpanjang terlebih dahulu, sebagai KATA UTUH
    # (supaya "hai" tidak cocok dengan "thailand").
    for _, intent, regexes in _prepared_intents():
        for regex in regexes:
            if regex.search(normalized):
                return intent

    # Deteksi pencarian berita berdasarkan topik
    words = normalized.split()

    if "berita" in words and extract_keywords(message):
        return _intent_by_tag("cari_berita")

    return _intent_by_tag("fallback")


# ==================================================
# FORMAT NEWS
# ==================================================

def format_news(rows):
    results = []

    for row in rows:
        summary = row.get("ringkasan") or ""

        if not summary:
            summary = (row.get("isi_berita") or "")[:300]

        results.append({
            "id": row["id"],
            "judul": row["judul"],
            "sumber": row["sumber"],
            "tanggal_terbit": row["tanggal_terbit"],
            "ringkasan": summary,
            "url": row["url"],
            "topik": row.get("nama_topik") or "Belum dikategorikan",
            "sentimen": row.get("label_sentimen") or "Belum dianalisis"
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


def get_latest_news(limit=5, pool=100):
    """
    Mengambil berita dengan tanggal terbit paling baru.

    Ambil `pool` berita yang terakhir masuk database, lalu urutkan
    berdasarkan tanggal terbit (di-parse di Python, karena kolom
    tanggal_terbit berupa teks).
    """

    with get_connection() as connection:
        rows = connection.execute("""
            SELECT
                b.id,
                b.judul,
                b.sumber,
                b.tanggal_terbit,
                b.ringkasan,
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
            ORDER BY b.created_at DESC, b.id DESC
            LIMIT ?
        """, (pool,)).fetchall()

    articles = [dict(row) for row in rows]

    articles.sort(
        key=lambda article: (
            parse_date(article["tanggal_terbit"]) or datetime.min
        ),
        reverse=True
    )

    return format_news(articles[:limit])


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

    # Cari berita relevan (campuran terbaru + lama)
    articles = search_relevant_articles(
        keywords,
        limit=5,
        balance_recent=True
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
            "topik": article["topik"] or "Belum dikategorikan",
            "sentimen": article["sentimen"] or "Belum dianalisis"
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

    # "Berita terbaru tentang banjir" -> cari berita bertopik banjir,
    # bukan menampilkan berita terakhir secara umum.
    if tag == "berita_terbaru" and extract_keywords(message, intent):
        intent = _intent_by_tag("cari_berita") or intent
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
        "perbandingan_berita",
        "kajian_berita"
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

        articles = search_relevant_articles(
            keywords,
            limit=5,
            sentiment=sentiment,
            balance_recent=False
        )

        news = format_news(articles)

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

            # Ringkasan sentimen untuk pertanyaan sentimen umum.
            if tag == "sentimen_berita" and sentiment is None:
                counts = Counter(
                    (item["sentimen"] or "").lower() for item in news
                )
                summary = ", ".join(
                    f"{jumlah} {label}"
                    for label, jumlah in counts.most_common()
                )
                response += (
                    f" Sentimen dari {len(news)} berita teratas tersebut: "
                    f"{summary}."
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
