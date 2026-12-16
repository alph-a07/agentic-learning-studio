@echo off
setlocal

:: Agentic Learning Studio CLI for Windows Command Prompt (als.cmd)
:: Thin forwarding shim: the canonical `als` entrypoint is the Python
:: script `bin/als`; `sds.cmd` remains supported as a legacy alias.

set "SCRIPT_DIR=%~dp0"
set "ALS_SCRIPT=%SCRIPT_DIR%als"

where python3 >nul 2>&1
if %errorlevel% equ 0 (
  set "PY_CMD=python3"
) else (
  where python >nul 2>&1
  if %errorlevel% equ 0 (
    set "PY_CMD=python"
  ) else (
    echo [ERROR] Python 3 was not found in your PATH. Please install Python 3 from https://python.org
    exit /b 1
  )
)

%PY_CMD% "%ALS_SCRIPT%" %*
exit /b %errorlevel%
