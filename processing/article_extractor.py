import time
import requests
import trafilatura

from datetime import datetime
from database.db import get_connection


# ==================================================
# CONFIGURATION
# ==================================================

REQUEST_TIMEOUT = 25
REQUEST_DELAY = 2
MIN_CONTENT_LENGTH = 200

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}


# ==================================================
# ARTICLE EXTRACTION
# ==================================================

def extract_article(url):
    """
    Mengambil teks utama artikel dari URL berita.
    Mengembalikan teks artikel atau None jika gagal.
    """

    try:
        response = requests.get(
            url,
            headers=HEADERS,
            timeout=REQUEST_TIMEOUT
        )

        response.raise_for_status()

        content = trafilatura.extract(
            response.text,
            url=url,
            include_comments=False,
            include_tables=False,
            favor_precision=True
        )

        if not content:
            return None

        content = content.strip()

        if len(content) < MIN_CONTENT_LENGTH:
            return None

        return content

    except requests.RequestException as error:
        print(f"Gagal mengakses URL: {error}")
        return None

    except Exception as error:
        print(f"Gagal mengekstrak artikel: {error}")
        return None


# ==================================================
# GET ARTICLES
# ==================================================

def get_pending_articles(limit=None, source=None):
    """
    Mengambil berita yang belum berhasil diekstrak.
    """

    conn = get_connection()

    try:
        query = """
            SELECT id, sumber, judul, url
            FROM berita
            WHERE status_isi != 'berhasil'
              AND url IS NOT NULL
              AND TRIM(url) != ''
        """

        parameters = []

        if source:
            query += " AND LOWER(sumber) = LOWER(?)"
            parameters.append(source)

        query += " ORDER BY id ASC"

        if limit is not None:
            query += " LIMIT ?"
            parameters.append(limit)

        articles = conn.execute(
            query,
            parameters
        ).fetchall()

        return articles

    finally:
        conn.close()


# ==================================================
# SAVE ARTICLE CONTENT
# ==================================================

def save_article_content(article_id, content):
    """
    Menyimpan isi artikel dan memperbarui status ekstraksi.
    """

    conn = get_connection()

    try:
        conn.execute("""
            UPDATE berita
            SET isi_berita = ?,
                status_isi = 'berhasil',
                konten_diambil_pada = ?
            WHERE id = ?
        """, (
            content,
            datetime.now().isoformat(timespec="seconds"),
            article_id
        ))

        conn.commit()

    finally:
        conn.close()


def save_failed_status(article_id):
    """
    Menandai artikel yang gagal diekstrak.
    """

    conn = get_connection()

    try:
        conn.execute("""
            UPDATE berita
            SET status_isi = 'gagal',
                konten_diambil_pada = ?
            WHERE id = ?
        """, (
            datetime.now().isoformat(timespec="seconds"),
            article_id
        ))

        conn.commit()

    finally:
        conn.close()


# ==================================================
# TEST EXTRACTION
# ==================================================

def test_extraction(limit=5, source=None):
    """
    Menguji ekstraksi tanpa menyimpan hasil ke database.
    """

    articles = get_pending_articles(
        limit=limit,
        source=source
    )

    print("\n" + "=" * 70)
    print("PENGUJIAN EKSTRAKSI ARTIKEL TILIEK")
    print(f"Jumlah artikel: {len(articles)}")
    print("=" * 70)

    berhasil = 0
    gagal = 0

    for index, article in enumerate(articles, start=1):

        print(f"\n[{index}/{len(articles)}]")
        print(f"ID       : {article['id']}")
        print(f"Sumber   : {article['sumber']}")
        print(f"Judul    : {article['judul']}")

        content = extract_article(article["url"])

        if content:
            berhasil += 1

            print("Status   : BERHASIL")
            print(f"Panjang  : {len(content)} karakter")
            print(f"Isi      :\n{content[:700]}")

        else:
            gagal += 1
            print("Status   : GAGAL")

        if index < len(articles):
            time.sleep(REQUEST_DELAY)

    print("\n" + "=" * 70)
    print("HASIL PENGUJIAN")
    print(f"Berhasil : {berhasil}")
    print(f"Gagal    : {gagal}")
    print("=" * 70)


# ==================================================
# TEST ALL SOURCES
# ==================================================

def test_by_source(limit_per_source=2):
    """
    Menguji beberapa artikel dari setiap sumber berita.
    Tidak menyimpan hasil ke database.
    """

    conn = get_connection()

    try:
        sources = conn.execute("""
            SELECT DISTINCT sumber
            FROM berita
            WHERE url IS NOT NULL
              AND TRIM(url) != ''
            ORDER BY sumber
        """).fetchall()

    finally:
        conn.close()

    total_berhasil = 0
    total_gagal = 0

    print("\n" + "=" * 70)
    print("PENGUJIAN EKSTRAKSI BERDASARKAN SUMBER")
    print(f"Jumlah sumber: {len(sources)}")
    print("=" * 70)

    for source in sources:

        source_name = source["sumber"]

        articles = get_pending_articles(
            limit=limit_per_source,
            source=source_name
        )

        print("\n" + "=" * 70)
        print(f"SUMBER: {source_name}")
        print("=" * 70)

        if not articles:
            print("Tidak ada artikel yang perlu diuji.")
            continue

        for article in articles:

            print(f"\nID    : {article['id']}")
            print(f"Judul : {article['judul']}")

            content = extract_article(article["url"])

            if content:
                total_berhasil += 1

                print("Status  : BERHASIL")
                print(f"Panjang : {len(content)} karakter")
                print(f"Cuplikan:\n{content[:400]}")

            else:
                total_gagal += 1
                print("Status  : GAGAL")

            time.sleep(REQUEST_DELAY)

    print("\n" + "=" * 70)
    print("REKAP PENGUJIAN")
    print(f"Berhasil : {total_berhasil}")
    print(f"Gagal    : {total_gagal}")
    print("=" * 70)


# ==================================================
# EXTRACT AND SAVE ALL ARTICLES
# ==================================================

def extract_all_articles(limit=None, source=None):
    """
    Mengekstrak dan menyimpan artikel ke database.

    Artikel berstatus berhasil tidak akan diproses ulang.
    limit=None berarti memproses seluruh artikel yang tersisa.
    """

    articles = get_pending_articles(
        limit=limit,
        source=source
    )

    total = len(articles)
    berhasil = 0
    gagal = 0

    print("\n" + "=" * 70)
    print("EKSTRAKSI ARTIKEL TILIEK")
    print(f"Artikel dalam antrean: {total}")
    print(f"Sumber: {source or 'Semua sumber'}")
    print("=" * 70)

    for index, article in enumerate(articles, start=1):

        print(f"\n[{index}/{total}]")
        print(f"ID     : {article['id']}")
        print(f"Sumber : {article['sumber']}")
        print(f"Judul  : {article['judul']}")

        content = extract_article(article["url"])

        if content:
            save_article_content(
                article["id"],
                content
            )

            berhasil += 1

            print("Status : BERHASIL DISIMPAN")
            print(f"Panjang: {len(content)} karakter")

        else:
            save_failed_status(article["id"])

            gagal += 1

            print("Status : GAGAL")

        print(f"Progres: {index}/{total}")

        if index < total:
            time.sleep(REQUEST_DELAY)

    print("\n" + "=" * 70)
    print("EKSTRAKSI SELESAI")
    print(f"Total diproses : {total}")
    print(f"Berhasil       : {berhasil}")
    print(f"Gagal          : {gagal}")
    print("=" * 70)

    show_extraction_stats()


# ==================================================
# EXTRACTION STATISTICS
# ==================================================

def show_extraction_stats():

    conn = get_connection()

    try:
        total = conn.execute("""
            SELECT COUNT(*) FROM berita
        """).fetchone()[0]

        stats = conn.execute("""
            SELECT status_isi, COUNT(*) AS jumlah
            FROM berita
            GROUP BY status_isi
        """).fetchall()

        print("\nSTATISTIK ISI ARTIKEL")
        print("=" * 40)
        print(f"Total berita: {total}")

        for row in stats:
            print(f"{row['status_isi']}: {row['jumlah']}")

        isi_tersedia = conn.execute("""
            SELECT COUNT(*)
            FROM berita
            WHERE isi_berita IS NOT NULL
              AND TRIM(isi_berita) != ''
        """).fetchone()[0]

        print(f"Isi tersedia: {isi_tersedia}")
        print("=" * 40)

    finally:
        conn.close()


# ==================================================
# MAIN PROGRAM
# ==================================================

if __name__ == "__main__":
    extract_all_articles(limit=100)
