@echo off
setlocal
chcp 65001 >nul
title Сборка VISOR (приложение + установщик)
cd /d "%~dp0"
if not exist visor_app.vpk (echo Распакуйте весь архив и запустите файл из папки. & pause & exit /b 1)

set "PY="
py -3.12 -c "print(1)" >nul 2>&1 && set "PY=py -3.12"
if not defined PY (
    echo Нужен Python 3.12 ^(защищённый код собран под 3.12^). Ставлю через winget...
    winget install --id Python.Python.3.12 -e --accept-source-agreements --accept-package-agreements
    echo Закройте окно и запустите файл заново.
    pause
    exit /b 1
)
echo [1/3] Пакеты...
%PY% -m pip install --quiet --upgrade pyinstaller pywebview || (echo Ошибка pip & pause & exit /b 1)
echo [2/3] Сборка VISOR.exe (2-3 минуты)...
%PY% -m PyInstaller --noconfirm --onefile --noconsole --name VISOR --icon icon.ico --collect-all webview --hidden-import wave --hidden-import logging.handlers --hidden-import http.server --hidden-import locale --hidden-import winreg --add-data "visor_app.vpk;." launcher.py >build.log 2>&1
if not exist dist\VISOR.exe (echo Ошибка сборки VISOR.exe, смотрите build.log & pause & exit /b 1)
echo [3/3] Сборка установщика...
%PY% -m PyInstaller --noconfirm --onefile --noconsole --name VISOR_Setup --icon icon.ico --collect-all webview --hidden-import winreg --add-data "dist\VISOR.exe;." --add-data "visor_app.vpk;." installer_app.py >build_setup.log 2>&1
if not exist dist\VISOR_Setup.exe (echo Ошибка сборки установщика, смотрите build_setup.log & pause & exit /b 1)
copy /y dist\VISOR_Setup.exe "%~dp0VISOR_Setup.exe" >nul
echo.
echo Готово: %~dp0VISOR_Setup.exe
pause
