import os
import sqlite3
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
DATABASE = Path(os.getenv("TILIEK_DB", BASE_DIR / "database" / "tiliek.db"))

# Berita dalam N hari terakhir dianggap "terbaru".
RECENT_DAYS = 30

# Keyword pendek yang tetap valid (singkatan umum).
SHORT_KEYWORDS = {"as", "ri", "uu"}

# Negara yang disebutkan secara eksplisit dalam pertanyaan.
# Setiap grup berisi sinonim; berita cukup memuat salah satunya.
COUNTRY_GROUPS = [
    ("indonesia",), ("jepang",), ("inggris", "britania"),
    ("amerika", "as"), ("china", "tiongkok"), ("rusia",),
    ("ukraina",), ("israel",), ("palestina",), ("iran",),
    ("india",), ("australia",), ("korea",), ("singapura",),
    ("malaysia",), ("thailand",), ("vietnam",), ("filipina",),
    ("kanada",), ("jerman",), ("prancis",), ("italia",),
    ("arab",), ("turki",),
]

COUNTRY_LOOKUP = {
    term: group for group in COUNTRY_GROUPS for term in group
}


def get_connection():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


# ==================================================
# TANGGAL
# ==================================================

def parse_date(date_string):
    """
    Mengubah string tanggal menjadi datetime (tanpa timezone,
    waktu lokal server). Mendukung format RFC 2822 (RSS)
    dan ISO 8601. Mengembalikan None jika gagal.
    """

    if not date_string:
        return None

    value = str(date_string).strip()
    parsed = None

    try:
        parsed = parsedate_to_datetime(value)
    except (ValueError, TypeError, IndexError, OverflowError):
        parsed = None

    if parsed is None:
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None

    if parsed.tzinfo is not None:
        parsed = parsed.astimezone().replace(tzinfo=None)

    return parsed


def classify_datetime(article_date):
    if article_date is None:
        return "tidak diketahui"

    cutoff_date = datetime.now() - timedelta(days=RECENT_DAYS)

    return "terbaru" if article_date >= cutoff_date else "lama"


def classify_article_date(date_string):
    """
    Mengelompokkan berita berdasarkan tanggal publikasi.
    Berita dalam 30 hari terakhir dianggap terbaru.
    """

    return classify_datetime(parse_date(date_string))


# ==================================================
# PENCARIAN
# ==================================================

def like_term(keyword):
    """
    Keyword pendek (mis. "as") dicocokkan sebagai kata utuh
    dengan spasi di kiri-kanan agar tidak cocok ke "kasus", "pasar", dll.
    """

    if len(keyword) < 3:
        return f"% {keyword} %"

    return f"%{keyword}%"


def search_relevant_articles(
    keywords,
    limit=5,
    sentiment=None,
    balance_recent=True
):
    """
    Mencari berita berdasarkan relevansi.

    balance_recent=True  -> campuran ~60% berita terbaru dan ~40%
                            berita lama (untuk analisis AI).
    balance_recent=False -> murni berdasarkan relevansi lalu tanggal
                            (untuk pencarian berita biasa).

    sentiment (opsional): "positif" / "negatif" / "netral".
    """

    if not keywords:
        return []

    conditions = []
    score_cases = []
    score_parameters = []
    search_parameters = []

    for keyword in keywords:
        term = like_term(keyword)

        conditions.append("""
            (
                b.judul LIKE ?
                OR b.ringkasan LIKE ?
                OR b.isi_berita LIKE ?
                OR EXISTS (
                    SELECT 1
                    FROM hasil_clustering hc3
                    JOIN topik t3 ON t3.id = hc3.topik_id
                    WHERE hc3.berita_id = b.id
                    AND (
                        t3.nama_topik LIKE ?
                        OR t3.kata_kunci LIKE ?
                    )
                )
            )
        """)
        search_parameters.extend([term] * 5)

        score_cases.append("""
            CASE
                WHEN b.judul LIKE ? THEN 5
                WHEN b.ringkasan LIKE ? THEN 3
                WHEN b.isi_berita LIKE ? THEN 1
                WHEN EXISTS (
                    SELECT 1
                    FROM hasil_clustering hc4
                    JOIN topik t4 ON t4.id = hc4.topik_id
                    WHERE hc4.berita_id = b.id
                    AND (
                        t4.nama_topik LIKE ?
                        OR t4.kata_kunci LIKE ?
                    )
                ) THEN 1
                ELSE 0
            END
        """)
        score_parameters.extend([term] * 5)

    score_query = " + ".join(score_cases)

    # Pencarian awal: salah satu keyword cocok (OR), diurutkan dengan skor.
    where_clause = "(" + " OR ".join(conditions) + ")"

    # Negara yang disebut wajib ada di berita (salah satu sinonimnya).
    anchor_groups = []

    for keyword in keywords:
        group = COUNTRY_LOOKUP.get(keyword)

        if group and group not in anchor_groups:
            anchor_groups.append(group)

    anchor_parameters = []

    for group in anchor_groups:
        parts = []

        for country in group:
            term = like_term(country)
            parts.append(
                "(b.judul LIKE ? OR b.ringkasan LIKE ? OR b.isi_berita LIKE ?)"
            )
            anchor_parameters.extend([term, term, term])

        where_clause += " AND (" + " OR ".join(parts) + ")"

    # Filter sentimen (memakai hasil analisis sentimen terbaru).
    sentiment_parameters = []

    if sentiment:
        where_clause += """
            AND LOWER((
                SELECT hs5.label_sentimen
                FROM hasil_sentimen hs5
                WHERE hs5.berita_id = b.id
                ORDER BY hs5.processed_at DESC
                LIMIT 1
            )) = ?
        """
        sentiment_parameters.append(sentiment.lower())

    # Ambil kandidat lebih banyak agar tersedia pilihan
    # untuk kelompok berita terbaru dan berita lama.
    candidate_limit = max(limit * 8, 40)

    # Catatan: tanggal_terbit berupa teks (bukan format sortable),
    # jadi pengurutan tanggal dilakukan di Python setelah di-parse.
    query = f"""
        SELECT
            b.id,
            b.judul,
            b.sumber,
            b.tanggal_terbit,
            b.ringkasan,
            b.isi_berita,
            b.status_isi,
            b.url,

            ({score_query}) AS relevance_score,

            (
                SELECT t2.nama_topik
                FROM hasil_clustering hc2
                JOIN topik t2 ON t2.id = hc2.topik_id
                WHERE hc2.berita_id = b.id
                ORDER BY hc2.processed_at DESC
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

        WHERE {where_clause}

        ORDER BY relevance_score DESC, b.id DESC

        LIMIT ?
    """

    parameters = (
        score_parameters
        + search_parameters
        + anchor_parameters
        + sentiment_parameters
        + [candidate_limit]
    )

    with get_connection() as connection:
        rows = connection.execute(query, parameters).fetchall()

    candidates = [dict(row) for row in rows]

    if not candidates:
        return []

    for article in candidates:
        article["_dt"] = parse_date(article["tanggal_terbit"])
        article["kategori_waktu"] = classify_datetime(article["_dt"])

    def sort_key(article):
        return (article["relevance_score"], article["_dt"] or datetime.min)

    candidates.sort(key=sort_key, reverse=True)

    # Untuk limit kecil atau pencarian biasa, relevansi lebih penting
    # daripada pembagian terbaru/lama.
    if not balance_recent or limit < 3:
        selected = candidates[:limit]
    else:
        recent_articles = [
            a for a in candidates if a["kategori_waktu"] == "terbaru"
        ]
        older_articles = [
            a for a in candidates if a["kategori_waktu"] == "lama"
        ]

        # Pembagian kuota: sekitar 60% terbaru dan 40% lama.
        recent_limit = (limit * 3) // 5
        older_limit = limit - recent_limit

        selected = recent_articles[:recent_limit] + older_articles[:older_limit]

        # Isi kuota yang masih kosong dari kandidat yang belum terpilih
        # (sudah terurut berdasarkan relevansi).
        selected_ids = {a["id"] for a in selected}

        for article in candidates:
            if len(selected) >= limit:
                break

            if article["id"] not in selected_ids:
                selected.append(article)
                selected_ids.add(article["id"])

        selected.sort(key=sort_key, reverse=True)

    selected = selected[:limit]

    for article in selected:
        article.pop("_dt", None)

    return selected


def build_news_context(news_list, max_chars=12000):
    """
    Menyiapkan konteks berita untuk diberikan kepada AI.
    Anggaran karakter dibagi rata per artikel agar artikel
    pertama tidak menghabiskan seluruh konteks.
    """

    usable = []

    for article in news_list:
        content = (
            article.get("isi_berita")
            or article.get("ringkasan")
            or ""
        ).strip()

        if content:
            usable.append((article, content))

    if not usable:
        return []

    per_article = max_chars // len(usable)

    contexts = []

    for article, content in usable:
        contexts.append({
            "id": article["id"],
            "judul": article["judul"],
            "sumber": article["sumber"],
            "tanggal": article["tanggal_terbit"],
            "topik": article.get("nama_topik"),
            "sentimen": article.get("label_sentimen"),
            "status_isi": article.get("status_isi"),
            "relevance_score": article.get("relevance_score", 0),
            "kategori_waktu": article.get("kategori_waktu", "tidak diketahui"),
            "isi": content[:per_article],
            "url": article["url"]
        })

    return contexts
