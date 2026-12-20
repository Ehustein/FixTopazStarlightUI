@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================
echo  TopazStarlightUI - License patch
echo ============================================
echo.

where py >nul 2>nul
if %errorlevel%==0 (
    py -3 fix_license_patch.py
) else (
    where python >nul 2>nul
    if %errorlevel%==0 (
        python fix_license_patch.py
    ) else (
        echo [ERROR] Python not found. Install Python 3 first.
    )
)

echo.
pause
