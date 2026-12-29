@echo off
setlocal
cd /d "%~dp0\..\.."

set "CSC=C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if not exist "%CSC%" (
    echo [ERROR] .NET Framework C# compiler not found at %CSC%
    exit /b 1
)

if not exist "scripts\launcher\discvault.ico" (
    echo [ERROR] Missing scripts\launcher\discvault.ico
    exit /b 1
)

"%CSC%" /nologo /optimize+ /target:winexe /win32icon:scripts\launcher\discvault.ico /out:DiscVault.exe /reference:System.Windows.Forms.dll,System.Drawing.dll scripts\launcher\DiscVaultLauncher.cs
if errorlevel 1 (
    echo [ERROR] DiscVault.exe build failed.
    exit /b 1
)

for %%I in ("DiscVault.exe") do echo Built DiscVault.exe (%%~zI bytes)
