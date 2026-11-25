import sqlite3
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[2]
DATABASE = BASE_DIR / "database" / "tiliek.db"


def get_connection():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


def search_relevant_articles(keywords, limit=5):
    """
    Mencari berita berdasarkan judul, ringkasan,
    isi lengkap, dan topik berita.
    """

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

        term = f"%{keyword}%"
        parameters.extend([term] * 5)

    where_clause = " OR ".join(conditions)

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

        LEFT JOIN hasil_clustering hc
            ON hc.berita_id = b.id

        LEFT JOIN topik t
            ON t.id = hc.topik_id

        WHERE {where_clause}

        GROUP BY b.id
        ORDER BY b.tanggal_terbit DESC
        LIMIT ?
    """

    parameters.append(limit)

    with get_connection() as connection:
        rows = connection.execute(
            query, parameters
        ).fetchall()

    return [dict(row) for row in rows]


def build_news_context(news_list, max_chars=12000):
    """
    Menyiapkan konteks berita untuk diberikan kepada AI.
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
            "isi": content,
            "url": article["url"]
        })

        total_chars += len(content)

    return contexts
