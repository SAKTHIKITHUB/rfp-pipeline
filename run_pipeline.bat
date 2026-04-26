@echo off
echo ============================================
echo   RFP Document Intelligence Pipeline
echo ============================================
echo.

cd /d "%~dp0"

echo [Step 1] Cleaning old output files...
if exist output.txt del output.txt
if exist parsed\local_chunks.json del parsed\local_chunks.json
echo Done.
echo.

echo [Step 2] Running the pipeline...
echo This may take 1-2 minutes (loading AI model + processing PDF)
echo.

py main.py

echo.
echo ============================================
echo   Pipeline Complete!
echo ============================================
echo.
echo Check output.txt for the generated Q&A pairs.
echo.
pause
