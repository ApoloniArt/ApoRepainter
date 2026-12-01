@echo off
rem ApoRepainter test runner - just double-click this file.
rem It uses the Python that comes with ComfyUI portable if it can find it.
setlocal
cd /d "%~dp0"
set "PY="
if exist "..\..\..\python_embeded\python.exe" set "PY=..\..\..\python_embeded\python.exe"
if not defined PY if exist "..\..\python_embeded\python.exe" set "PY=..\..\python_embeded\python.exe"
if not defined PY set "PY=python"
echo Using: %PY%
"%PY%" -I tests\run_all.py
echo.
echo Results were also saved to tests\test_results.txt - please send me that file.
pause
