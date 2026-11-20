import sqlite3
from pathlib import Path
from email.utils import parsedate_to_datetime
from datetime import date, timedelta

from flask import Flask, render_template, request


app = Flask(__name__)


# ==================================================
# DATABASE CONFIGURATION
# ==================================================

BASE_DIR = Path(__file__).resolve().parent.parent
DATABASE = BASE_DIR / "database" / "tiliek.db"


def parse_rss_date(value):
    if not value:
        return None

    try:
        return parsedate_to_datetime(value).date().isoformat()
    except (TypeError, ValueError, OverflowError):
        return None


def get_db_connection():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row

    connection.create_function(
        "PARSE_RSS_DATE",
        1,
        parse_rss_date
    )

    return connection


# ==================================================
# SOROTAN DATA
# ==================================================


def get_sorotan_data():
    today = date.today()
    start_date = today - timedelta(days=29)

    with get_db_connection() as connection:

        # Total seluruh berita
        total_news = connection.execute("""
            SELECT COUNT(*)
            FROM berita
        """).fetchone()[0]

        # Total sumber media unik
        total_sources = connection.execute("""
            SELECT COUNT(DISTINCT sumber)
            FROM berita
            WHERE sumber IS NOT NULL
            AND TRIM(sumber) != ''
        """).fetchone()[0]

        # Total berita yang sudah memiliki topik aktif
        clustered_news = connection.execute("""
            SELECT COUNT(DISTINCT hc.berita_id)
            FROM hasil_clustering hc
            JOIN topik t ON hc.topik_id = t.id
            WHERE t.aktif = 1
        """).fetchone()[0]

        # Daftar topik berdasarkan jumlah berita
        top_topics = connection.execute("""
            SELECT
                t.id,
                t.nama_topik,
                COUNT(DISTINCT hc.berita_id) AS jumlah_berita
            FROM topik t
            JOIN hasil_clustering hc
                ON hc.topik_id = t.id
            WHERE t.aktif = 1
            GROUP BY t.id, t.nama_topik
            ORDER BY jumlah_berita DESC
        """).fetchall()

        # Aktivitas berita per hari selama 30 hari terakhir
        activity_data = connection.execute("""
            SELECT
                PARSE_RSS_DATE(tanggal_terbit) AS tanggal,
                COUNT(*) AS jumlah
            FROM berita
            WHERE PARSE_RSS_DATE(tanggal_terbit) BETWEEN ? AND ?
            GROUP BY PARSE_RSS_DATE(tanggal_terbit)
            ORDER BY tanggal ASC
        """, (
            start_date.isoformat(),
            today.isoformat()
        )).fetchall()

    # Menyiapkan data topik
    topics = []

    for topic in top_topics:
        jumlah = topic["jumlah_berita"]

        topics.append({
            "nama_topik": topic["nama_topik"],
            "jumlah_berita": jumlah,
            "persentase": round(
                jumlah / clustered_news * 100, 1
            ) if clustered_news else 0
        })

    # Mengubah hasil query menjadi dictionary tanggal: jumlah
    activity_map = {
        row["tanggal"]: row["jumlah"]
        for row in activity_data
        if row["tanggal"]
    }

    # Membuat 30 tanggal, termasuk tanggal tanpa berita
    news_activity_labels = []
    news_activity_values = []

    for day in range(30):
        current_date = start_date + timedelta(days=day)
        date_key = current_date.isoformat()

        news_activity_labels.append(
            current_date.strftime("%d/%m")
        )

        news_activity_values.append(
            activity_map.get(date_key, 0)
        )

    return {
        "total_news": total_news,
        "total_topics": len(topics),
        "total_sources": total_sources,
        "top_topics": topics,
        "news_activity_labels": news_activity_labels,
        "news_activity_values": news_activity_values
    }


# ==================================================
# SOROTAN
# ==================================================

@app.route("/")
@app.route("/sorotan")
def sorotan():
    return render_template(
        "sorotan.html",
        **get_sorotan_data()
    )


# ==================================================
# TELUSUR
# ==================================================

@app.route("/telusur")
def telusur():
    keyword = request.args.get("q", "").strip()
    sumber = request.args.get("sumber", "").strip()
    tanggal_dari = request.args.get("dari", "").strip()
    tanggal_sampai = request.args.get("sampai", "").strip()

    try:
        page = max(1, int(request.args.get("page", 1)))
    except ValueError:
        page = 1

    per_page = 10
    offset = (page - 1) * per_page

    conditions = []
    parameters = []

    # Search by title and summary
    if keyword:
        conditions.append(
            "(judul LIKE ? OR ringkasan LIKE ?)"
        )
        search_keyword = f"%{keyword}%"
        parameters.extend([search_keyword, search_keyword])

    # Filter by media source
    if sumber:
        conditions.append("sumber = ?")
        parameters.append(sumber)

    # Filter by publication date
    if tanggal_dari:
        conditions.append(
            "PARSE_RSS_DATE(tanggal_terbit) >= ?"
        )
        parameters.append(tanggal_dari)

    if tanggal_sampai:
        conditions.append(
            "PARSE_RSS_DATE(tanggal_terbit) <= ?"
        )
        parameters.append(tanggal_sampai)

    where_clause = ""

    if conditions:
        where_clause = "WHERE " + " AND ".join(conditions)

    with get_db_connection() as connection:

        # Get available media sources
        sources = connection.execute("""
            SELECT DISTINCT sumber
            FROM berita
            WHERE sumber IS NOT NULL
            AND TRIM(sumber) != ''
            ORDER BY sumber ASC
        """).fetchall()

        # Count matching news
        total_news = connection.execute(
            f"""
            SELECT COUNT(*)
            FROM berita
            {where_clause}
            """,
            parameters
        ).fetchone()[0]

        # Calculate pagination
        total_pages = (total_news + per_page - 1) // per_page

        if total_pages > 0 and page > total_pages:
            page = total_pages
            offset = (page - 1) * per_page

        # Get news data
        news = connection.execute(
            f"""
            SELECT
                id,
                sumber,
                judul,
                url,
                tanggal_terbit,
                ringkasan
            FROM berita
            {where_clause}
            ORDER BY
                PARSE_RSS_DATE(tanggal_terbit) DESC,
                created_at DESC
            LIMIT ? OFFSET ?
            """,
            parameters + [per_page, offset]
        ).fetchall()

    return render_template(
        "telusur.html",
        news=news,
        sources=sources,
        keyword=keyword,
        selected_source=sumber,
        tanggal_dari=tanggal_dari,
        tanggal_sampai=tanggal_sampai,
        total_news=total_news,
        page=page,
        total_pages=total_pages
    )


# ==================================================
# PETA ISU
# ==================================================

@app.route("/peta-isu")
def peta_isu():
    return render_template("home.html")


# ==================================================
# CHATBOT
# ==================================================

@app.route("/chatbot")
def chatbot():
    return render_template("home.html")


# ==================================================
# TENTANG
# ==================================================

@app.route("/tentang")
def tentang():
    return render_template("tentang.html")


# ==================================================
# RUN APPLICATION
# ==================================================

if __name__ == "__main__":
    app.run(debug=True)
