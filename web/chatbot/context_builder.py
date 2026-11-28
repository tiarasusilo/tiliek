import sqlite3
from pathlib import Path

from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime

BASE_DIR = Path(__file__).resolve().parents[2]
DATABASE = BASE_DIR / "database" / "tiliek.db"


def get_connection():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


def classify_article_date(date_string):
    """
    Mengelompokkan berita berdasarkan tanggal publikasi.
    Berita dalam 30 hari terakhir dianggap terbaru.
    """

    if not date_string:
        return "tidak diketahui"

    try:
        article_date = parsedate_to_datetime(date_string)

        if article_date.tzinfo is not None:
            article_date = article_date.astimezone().replace(tzinfo=None)

        cutoff_date = datetime.now() - timedelta(days=30)

        if article_date >= cutoff_date:
            return "terbaru"

        return "lama"

    except (ValueError, TypeError, OverflowError):
        return "tidak diketahui"

    
def search_relevant_articles(keywords, limit=5):
    """
    Mencari berita berdasarkan relevansi, kemudian menggabungkan
    berita terbaru dan berita lama yang relevan.

    Komposisi default:
    - 3 berita terbaru (30 hari terakhir)
    - 2 berita lama (lebih dari 30 hari)

    Jika salah satu kelompok tidak mencukupi,
    kekurangannya diisi dari kelompok lainnya.
    """

    if not keywords:
        return []

    conditions = []
    score_cases = []
    score_parameters = []
    search_parameters = []

    for keyword in keywords:
        term = f"%{keyword}%"

        condition = """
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
        """

        conditions.append(condition)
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
    where_clause = " OR ".join(conditions)

    # Ambil kandidat lebih banyak agar tersedia pilihan
    # untuk kelompok berita terbaru dan berita lama.
    candidate_limit = max(limit * 5, 20)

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

        ORDER BY relevance_score DESC, b.tanggal_terbit DESC

        LIMIT ?
    """

    parameters = (
        score_parameters
        + search_parameters
        + [candidate_limit]
    )

    with get_connection() as connection:
        rows = connection.execute(
            query, parameters
        ).fetchall()

    candidates = [dict(row) for row in rows]

    for article in candidates:
        article["kategori_waktu"] = classify_article_date(
            article["tanggal_terbit"]
        )

    if not candidates:
        return []

    # Pisahkan kandidat berdasarkan waktu publikasi.
    recent_articles = [
        article for article in candidates
        if article["kategori_waktu"] == "terbaru"
    ]

    older_articles = [
        article for article in candidates
        if article["kategori_waktu"] == "lama"
    ]

    # Urutkan setiap kelompok berdasarkan relevansi.
    recent_articles.sort(
        key=lambda article: (
            article["relevance_score"],
            article["tanggal_terbit"] or ""
        ),
        reverse=True
    )

    older_articles.sort(
        key=lambda article: (
            article["relevance_score"],
            article["tanggal_terbit"] or ""
        ),
        reverse=True
    )

    # Pembagian kuota: sekitar 60% terbaru dan 40% lama.
    recent_limit = (limit * 3) // 5
    older_limit = limit - recent_limit

    selected_recent = recent_articles[:recent_limit]
    selected_older = older_articles[:older_limit]

    selected = selected_recent + selected_older

    # Isi kuota yang masih kosong dari kandidat yang belum terpilih.
    selected_ids = {
        article["id"] for article in selected
    }

    remaining_articles = [
        article for article in candidates
        if article["id"] not in selected_ids
    ]

    remaining_articles.sort(
        key=lambda article: (
            article["relevance_score"],
            article["tanggal_terbit"] or ""
        ),
        reverse=True
    )

    while len(selected) < limit and remaining_articles:
        selected.append(remaining_articles.pop(0))

    return selected[:limit]


def build_news_context(news_list, max_chars=12000):
    """
    Menyiapkan konteks berita untuk diberikan kepada AI.
    Informasi waktu dan relevansi ikut disertakan.
    """

    contexts = []
    total_chars = 0

    for article in news_list:
        content = (
            article.get("isi_berita")
            or article.get("ringkasan")
            or ""
        ).strip()

        if not content:
            continue

        remaining = max_chars - total_chars

        if remaining <= 0:
            break

        content = content[:remaining]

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
            "isi": content,
            "url": article["url"]
        })

        total_chars += len(content)

    return contexts
