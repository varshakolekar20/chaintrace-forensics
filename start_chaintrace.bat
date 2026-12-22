@echo off
title ChainTrace - Crypto Transaction Forensics

echo Starting ChainTrace Backend (http://127.0.0.1:8000)...
pushd "%~dp0backend"
start "ChainTrace Backend" cmd /k python run_server.py
popd

echo Starting ChainTrace Frontend (http://localhost:5173)...
pushd "%~dp0frontend"
start "ChainTrace Frontend" cmd /k npm.cmd run dev
popd

echo Both servers are launching. Open http://localhost:5173 in your browser.
