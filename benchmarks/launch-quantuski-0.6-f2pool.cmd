@echo off
setlocal EnableExtensions
title Quantuski 0.6 / JETSKI-Miner 0.0.6 - F2Pool QTC

rem Cloud-prepared launcher. It only downloads/extracts this test miner into its own folder.
rem It does not modify or stop any other miner installation.

set "ROOT=%~dp0Quantuski-0.6-JETSKI-Miner"
set "ZIP=%ROOT%\JETSKI-Miner-Windows-0.0.6.zip"
set "URL=https://github.com/jtskxx/JETSKI-Miner/releases/download/0.0.6/JETSKI-Miner-Windows-0.0.6.zip"
set "EXPECTED=813c7327fb70b98de39043bf68bf1773de1a467de21494613a7444ff26787dd4"
set "POOL=qtc.f2pool.com:4500"
set "LOGIN=douglaszaratul.rig4070ti"

if not exist "%ROOT%" mkdir "%ROOT%"
if errorlevel 1 goto :fail
pushd "%ROOT%"

if not exist "%ZIP%" (
  echo [1/4] Downloading official JETSKI-Miner 0.0.6 Windows package...
  curl.exe -fL --retry 3 --retry-delay 2 -o "%ZIP%" "%URL%"
  if errorlevel 1 goto :fail_pop
) else (
  echo [1/4] Existing package found.
)

echo [2/4] Verifying SHA-256...
set "ACTUAL="
for /f %%H in ('powershell -NoProfile -Command "(Get-FileHash -LiteralPath '%ZIP%' -Algorithm SHA256).Hash"') do set "ACTUAL=%%H"
if /I not "%ACTUAL%"=="%EXPECTED%" (
  echo ERROR: SHA-256 mismatch. Package will not be executed.
  echo Expected: %EXPECTED%
  echo Actual:   %ACTUAL%
  goto :fail_pop
)

echo [3/4] Extracting package...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Expand-Archive -LiteralPath '%ZIP%' -DestinationPath '%ROOT%' -Force"
if errorlevel 1 goto :fail_pop

set "MINER="
for /r "%ROOT%" %%F in (JETSKI-Miner.exe) do if not defined MINER set "MINER=%%F"
if not defined MINER (
  echo ERROR: JETSKI-Miner.exe was not found after extraction.
  goto :fail_pop
)

echo [4/4] Starting Quantus on F2Pool...
echo Miner:   JETSKI-Miner 0.0.6
echo Pool:    %POOL%
echo Login:   %LOGIN%
echo GPU:     all detected GPUs
echo Dev fee: 2%% (per miner release documentation)
echo Auto-update disabled to keep this test pinned to 0.0.6.
echo.
pushd "%~dp0"
pushd "%ROOT%"
"%MINER%" -a quantus -u "%LOGIN%" -p "%POOL%" --no-auto-update --log 2
set "RC=%ERRORLEVEL%"
popd
popd
echo.
echo Miner exited with code %RC%.
pause
popd
exit /b %RC%

:fail_pop
echo.
echo Launcher stopped. No miner was started.
pause
popd
exit /b 1

:fail
echo ERROR: Could not create the dedicated test folder:
echo %ROOT%
pause
exit /b 1
