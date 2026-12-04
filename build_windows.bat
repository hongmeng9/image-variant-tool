@echo off
chcp 65001 >nul
REM 在 Windows 上双击运行本脚本，自动生成 exe
cd /d "%~dp0"

python -m pip install --upgrade pip
python -m pip install -r requirements.txt pyinstaller
python -m PyInstaller app.spec --noconfirm

echo.
echo 生成完成：dist\主图变体生成器\主图变体生成器.exe
echo 素材文件夹 custom_assets 会自动创建在 exe 同目录。
pause
