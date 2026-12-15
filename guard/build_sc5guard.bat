@echo off
setlocal
cd /d "%~dp0"
call "D:\Software\Microsoft Visual Studio\VC\Auxiliary\Build\vcvars32.bat" >nul
if errorlevel 1 exit /b 1
cl /nologo /LD /O2 /MT /EHsc /DUNICODE /D_UNICODE /D_WIN32_WINNT=0x0601 SC5Guard.cpp /Fe:SC5Guard.asi /link /SUBSYSTEM:WINDOWS dbghelp.lib bcrypt.lib version.lib
exit /b %errorlevel%
