import sqlite3
from pathlib import Path
from email.utils import parsedate_to_datetime
from datetime import date, timedelta

from flask import Flask, render_template, request
from flask import jsonify
from chatbot.engine import process_message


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
# PETA ISU DATA
# ==================================================

def get_peta_isu_data():

    today = date.today()
    start_date = today - timedelta(days=29)

    with get_db_connection() as connection:

        # Semua topik aktif, termasuk yang belum memiliki berita
        topic_data = connection.execute("""
            SELECT
                t.id,
                t.nama_topik,
                t.kata_kunci,
                COUNT(DISTINCT hc.berita_id) AS jumlah_berita
            FROM topik t
            LEFT JOIN hasil_clustering hc
                ON hc.topik_id = t.id
            WHERE t.aktif = 1
            GROUP BY
                t.id,
                t.nama_topik,
                t.kata_kunci
            ORDER BY
                jumlah_berita DESC,
                t.nama_topik ASC
        """).fetchall()

        # Total berita unik yang sudah masuk topik aktif
        total_analyzed = connection.execute("""
            SELECT COUNT(DISTINCT hc.berita_id)
            FROM hasil_clustering hc
            JOIN topik t ON t.id = hc.topik_id
            WHERE t.aktif = 1
        """).fetchone()[0]

        # Sentimen per topik
        sentiment_rows = connection.execute("""
            SELECT
                hc.topik_id,

                COUNT(DISTINCT CASE
                    WHEN LOWER(TRIM(hs.label_sentimen))
                        IN ('positif', 'positive')
                    THEN hc.berita_id
                END) AS positif,

                COUNT(DISTINCT CASE
                    WHEN LOWER(TRIM(hs.label_sentimen))
                        IN ('netral', 'neutral')
                    THEN hc.berita_id
                END) AS netral,

                COUNT(DISTINCT CASE
                    WHEN LOWER(TRIM(hs.label_sentimen))
                        IN ('negatif', 'negative')
                    THEN hc.berita_id
                END) AS negatif

            FROM hasil_clustering hc

            JOIN topik t
                ON t.id = hc.topik_id

            JOIN hasil_sentimen hs
                ON hs.berita_id = hc.berita_id

            WHERE t.aktif = 1

            GROUP BY hc.topik_id
        """).fetchall()

        # Sentimen seluruh berita pada topik aktif
        overall_sentiment = connection.execute("""
            SELECT
                COUNT(DISTINCT CASE
                    WHEN LOWER(TRIM(hs.label_sentimen))
                        IN ('positif', 'positive')
                    THEN hc.berita_id
                END) AS positif,

                COUNT(DISTINCT CASE
                    WHEN LOWER(TRIM(hs.label_sentimen))
                        IN ('netral', 'neutral')
                    THEN hc.berita_id
                END) AS netral,

                COUNT(DISTINCT CASE
                    WHEN LOWER(TRIM(hs.label_sentimen))
                        IN ('negatif', 'negative')
                    THEN hc.berita_id
                END) AS negatif

            FROM hasil_clustering hc

            JOIN topik t
                ON t.id = hc.topik_id

            JOIN hasil_sentimen hs
                ON hs.berita_id = hc.berita_id

            WHERE t.aktif = 1
        """).fetchone()

        # Aktivitas berita berdasarkan tanggal dan topik
        trend_rows = connection.execute("""
            SELECT
                hc.topik_id,
                PARSE_RSS_DATE(b.tanggal_terbit) AS tanggal,
                COUNT(DISTINCT b.id) AS jumlah

            FROM hasil_clustering hc

            JOIN topik t
                ON t.id = hc.topik_id

            JOIN berita b
                ON b.id = hc.berita_id

            WHERE t.aktif = 1
                AND PARSE_RSS_DATE(b.tanggal_terbit)
                    BETWEEN ? AND ?

            GROUP BY
                hc.topik_id,
                PARSE_RSS_DATE(b.tanggal_terbit)

            ORDER BY tanggal ASC
        """, (
            start_date.isoformat(),
            today.isoformat()
        )).fetchall()

        # Aktivitas seluruh berita dari topik aktif
        overall_trend_rows = connection.execute("""
            SELECT
                PARSE_RSS_DATE(b.tanggal_terbit) AS tanggal,
                COUNT(DISTINCT b.id) AS jumlah

            FROM hasil_clustering hc

            JOIN topik t
                ON t.id = hc.topik_id

            JOIN berita b
                ON b.id = hc.berita_id

            WHERE t.aktif = 1
                AND PARSE_RSS_DATE(b.tanggal_terbit)
                    BETWEEN ? AND ?

            GROUP BY PARSE_RSS_DATE(b.tanggal_terbit)

            ORDER BY tanggal ASC
        """, (
            start_date.isoformat(),
            today.isoformat()
        )).fetchall()


    # ==============================================
    # MENYIAPKAN DAFTAR TOPIK
    # ==============================================

    topics = []

    for topic in topic_data:
        topics.append({
            "id": topic["id"],
            "nama_topik": topic["nama_topik"],
            "kata_kunci": topic["kata_kunci"] or "-",
            "jumlah_berita": topic["jumlah_berita"]
        })

    total_topics = len(topics)

    largest_topic = (
        topics[0]["nama_topik"]
        if topics and topics[0]["jumlah_berita"] > 0
        else "-"
    )


    # ==============================================
    # MENYIAPKAN DATA SENTIMEN
    # ==============================================

    sentiment_data = {}

    def format_sentiment(row):
        positif = row["positif"] or 0
        netral = row["netral"] or 0
        negatif = row["negatif"] or 0

        total = positif + netral + negatif

        return {
            "positif": positif,
            "netral": netral,
            "negatif": negatif,
            "total": total,
            "persentase": [
                round(positif / total * 100, 1) if total else 0,
                round(netral / total * 100, 1) if total else 0,
                round(negatif / total * 100, 1) if total else 0
            ]
        }

    sentiment_data["all"] = format_sentiment(overall_sentiment)

    for row in sentiment_rows:
        sentiment_data[str(row["topik_id"])] = format_sentiment(row)


    # ==============================================
    # MENYIAPKAN LABEL TANGGAL
    # ==============================================

    trend_labels = []
    date_keys = []

    for day in range(30):
        current_date = start_date + timedelta(days=day)

        date_keys.append(current_date.isoformat())
        trend_labels.append(current_date.strftime("%d/%m"))


    # ==============================================
    # MENYIAPKAN DATA DENYUT ISU
    # ==============================================

    trend_data = {
        "all": [0] * 30
    }

    date_index = {
        date_key: index
        for index, date_key in enumerate(date_keys)
    }

    for row in overall_trend_rows:
        tanggal = row["tanggal"]

        if tanggal in date_index:
            trend_data["all"][date_index[tanggal]] = row["jumlah"]

    for topic in topics:
        trend_data[str(topic["id"])] = [0] * 30

    for row in trend_rows:
        tanggal = row["tanggal"]
        topic_id = str(row["topik_id"])

        if tanggal in date_index and topic_id in trend_data:
            trend_data[topic_id][date_index[tanggal]] = row["jumlah"]


    return {
        "topics": topics,
        "total_topics": total_topics,
        "total_analyzed": total_analyzed,
        "largest_topic": largest_topic,
        "sentiment_data": sentiment_data,
        "trend_labels": trend_labels,
        "trend_data": trend_data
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
    return render_template(
        "peta_isu.html",
        **get_peta_isu_data()
    )


# ==================================================
# CHATBOT
# ==================================================

@app.route("/chatbot")
def chatbot():
    return render_template("chatbot.html")

@app.route("/api/chatbot", methods=["POST"])
def api_chatbot():
    data = request.get_json(silent=True) or {}

    message = data.get("message", "")

    if not isinstance(message, str) or not message.strip():
        return jsonify({
            "intent": None,
            "response": "Silakan tuliskan pertanyaan terlebih dahulu.",
            "news": [],
            "topics": []
        }), 400

    try:
        result = process_message(message)
        return jsonify(result)

    except Exception:
        app.logger.exception("Terjadi kesalahan pada chatbot")

        return jsonify({
            "intent": "error",
            "response": (
                "Maaf, terjadi kendala saat memproses pertanyaan. "
                "Silakan coba kembali."
            ),
            "news": [],
            "topics": []
        }), 500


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
