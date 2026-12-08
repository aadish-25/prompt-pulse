@echo off
rem Vite dev server proxied to a local backend on port 8011.
set VITE_API_PROXY_TARGET=http://127.0.0.1:8011
cd /d "%~dp0"
npx vite --port 5173 --strictPort
