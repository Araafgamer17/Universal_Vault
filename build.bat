@echo off
setlocal
pushd "%~dp0"

python -m PyInstaller --clean --noconfirm "Universal Vault.spec"
if errorlevel 1 goto build_failed

echo.
echo Build succeeded: "%~dp0dist\UniversalVaultv1.90.exe"
popd
exit /b 0

:build_failed
echo.
echo Build failed.
popd
exit /b 1
