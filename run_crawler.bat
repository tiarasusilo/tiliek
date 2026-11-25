@echo off
cd /d "D:\SEMESTER 5\APLIKASI WEB\TILIEK"

echo ========================================
echo       TILIEK AUTOMATIC PROCESS
echo ========================================

echo.
echo [1/5] Crawling berita...
"D:\SEMESTER 5\APLIKASI WEB\TILIEK\venv\Scripts\python.exe" crawler.py
if errorlevel 1 goto error

echo.
echo [2/5] Ekstraksi isi berita...
"D:\SEMESTER 5\APLIKASI WEB\TILIEK\venv\Scripts\python.exe" -m processing.article_extractor
if errorlevel 1 goto error

echo.
echo [3/5] Preprocessing berita...
"D:\SEMESTER 5\APLIKASI WEB\TILIEK\venv\Scripts\python.exe" -m processing.preprocessing
if errorlevel 1 goto error

echo.
echo [4/5] Analisis sentimen IndoBERT...
"D:\SEMESTER 5\APLIKASI WEB\TILIEK\venv\Scripts\python.exe" -m processing.sentiment_analysis
if errorlevel 1 goto error

echo.
echo [5/5] Clustering berita...
"D:\SEMESTER 5\APLIKASI WEB\TILIEK\venv\Scripts\python.exe" -m processing.clustering
if errorlevel 1 goto error

echo.
echo ========================================
echo       SEMUA PROSES BERHASIL
echo ========================================

exit /b 0

:error
echo.
echo PROSES GAGAL. Periksa pesan error di atas.
echo ========================================
exit /b 1
