@echo off
setlocal EnableExtensions
title PeakMiner 2.16.1 - F2Pool QTC

rem Cloud-prepared launcher. It only downloads/extracts this test miner into its own folder.
rem It does not modify or stop any other miner installation.

set "ROOT=%~dp0PeakMiner-2.16.1"
set "ZIP=%ROOT%\peakminer-2.16.1-windows-x86_64.zip"
set "URL=https://github.com/peakminer/peakminer/releases/download/v2.16.1/peakminer-2.16.1-windows-x86_64.zip"
set "EXPECTED=cbb96d1066401fbd34632d7c2890edc99cd7c2631caf87c5259f4bf4cef787d2"
set "POOL=stratum+tcp://qtc.f2pool.com:4500"
set "LOGIN=douglaszaratul.rig4070ti"

if not exist "%ROOT%" mkdir "%ROOT%"
if errorlevel 1 goto :fail
pushd "%ROOT%"

if not exist "%ZIP%" (
  echo [1/4] Downloading official PeakMiner 2.16.1 Windows package...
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
for /r "%ROOT%" %%F in (peakminer.exe) do if not defined MINER set "MINER=%%F"
if not defined MINER (
  echo ERROR: peakminer.exe was not found after extraction.
  goto :fail_pop
)

echo.
echo IMPORTANT COMPATIBILITY WARNING:
echo PeakMiner official release notes say RTX 40-series Windows Quantus startup
echo was fixed in version 2.16.4. Version 2.16.1 may fail to start on this RTX 4070 Ti.
echo This launcher intentionally keeps your requested exact version 2.16.1.
echo.
echo [4/4] Starting Quantus on F2Pool...
echo Miner:   PeakMiner 2.16.1
echo Pool:    %POOL%
echo Login:   %LOGIN%
echo GPU:     all detected GPUs
echo Dev fee: 2%% (per miner release documentation)
echo.
pushd "%ROOT%"
"%MINER%" --coin quantus -o "%POOL%" -u "%LOGIN%"
set "RC=%ERRORLEVEL%"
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
