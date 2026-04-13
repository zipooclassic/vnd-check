@echo off
REM Service E Backend - uv 가상환경 실행 스크립트

REM vnd-chechk 루트를 PYTHONPATH에 추가 (common 모듈 인식)
set PYTHONPATH=d:\develop\workspace\devspace\vnd-chechk

echo [Service E Backend] PYTHONPATH=%PYTHONPATH%
echo [Service E Backend] 서버 시작 중... (http://localhost:8080)
echo [Service E Backend] API 문서: http://localhost:8080/docs

uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8080
