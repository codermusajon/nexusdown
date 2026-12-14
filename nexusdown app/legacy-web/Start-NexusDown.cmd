@echo off
setlocal
cd /d "%~dp0"
if not defined ANDROID_HOME set "ANDROID_HOME=%LOCALAPPDATA%\Android\Sdk"
set "ADB=%ANDROID_HOME%\platform-tools\adb.exe"
if not exist "%ADB%" (
  echo Android SDK platform-tools topilmadi. ANDROID_HOME ni tekshiring.
  goto failed
)
if not exist "..\.venv\Scripts\python.exe" (
  echo Django loyihasidagi .venv topilmadi.
  goto failed
)
"%ADB%" devices
"%ADB%" get-state >nul 2>&1
if errorlevel 1 (
  echo Bitta Android telefonni USB orqali ulang. USB debugging ni yoqing va telefonda ruxsat bering.
  goto failed
)
"%ADB%" reverse tcp:8000 tcp:8000
if errorlevel 1 goto failed
"%ADB%" install -r "NexusDown.apk"
if errorlevel 1 goto failed
set "SECURE_SSL_REDIRECT=false"
set "SECURE_COOKIES=false"
set "ALLOWED_HOSTS=127.0.0.1,localhost"
echo Django tayyor bo'lgach telefonda NexusDown ilovasini oching. Oynani ochiq qoldiring.
"..\.venv\Scripts\python.exe" -B server\launch.py runserver 127.0.0.1:8000 --noreload
if errorlevel 1 goto failed
exit /b 0
:failed
pause
exit /b 1

