@echo off
setlocal
rem Mouse Pointer FX - build a single exe with PyInstaller
rem Output : dist\MousePointerFX.exe  (self-test report: dist\selftest.txt)
rem Usage  : build.bat           double-click, waits at the end
rem          build.bat nopause   unattended

cd /d "%~dp0"

echo [1/4] Checking build tools...
python -m pip install -r requirements.txt pyinstaller
if errorlevel 1 python -m pip install --user -r requirements.txt pyinstaller

echo [2/4] Checking icon...
if not exist "assets\icon.ico" python tools\make_icon.py

rem Build with a clean PATH (this Python + Windows only). Otherwise PyInstaller
rem picks up DLLs from other tools on PATH - e.g. Anaconda's icuuc.dll (ICU 73,
rem versioned exports) - and QtCore then fails in the exe with
rem "DLL load failed ... procedure could not be found".
for /f "delims=" %%i in ('python -c "import sys,os;print(os.path.dirname(sys.executable))"') do set "PYDIR=%%i"
set "PATH=%PYDIR%;%PYDIR%\Scripts;%SystemRoot%\System32;%SystemRoot%;%SystemRoot%\System32\Wbem"

echo [3/4] Building exe...
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name MousePointerFX --paths src --icon assets\icon.ico ^
  --hidden-import win32api --hidden-import win32con --hidden-import win32gui ^
  --hidden-import pynput.keyboard._win32 --hidden-import pynput.mouse._win32 ^
  run.py
if errorlevel 1 goto :fail

echo [4/4] Self-test of the built exe...
start "" /wait "dist\MousePointerFX.exe" --selftest "dist\selftest.txt"
if errorlevel 1 goto :fail

echo.
echo Done: dist\MousePointerFX.exe  (self-test passed: dist\selftest.txt)
goto :end

:fail
echo.
echo [ERROR] Build or self-test failed. Check the messages above and dist\selftest.txt
if /i not "%~1"=="nopause" pause
exit /b 1

:end
if /i not "%~1"=="nopause" pause
exit /b 0
