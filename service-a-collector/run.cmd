@echo off
REM Service A - uv 가상환경 실행 스크립트
REM Dockerfile에 영향 없이 로컬 개발용으로 사용

REM vnd-chechk 루트를 PYTHONPATH에 추가 (common 모듈 인식)
set PYTHONPATH=d:\develop\workspace\devspace\vnd-chechk

REM .env 파일 로드 (루트 .env 사용)
set ENV_FILE=..\..\.env
if exist %ENV_FILE% (
    for /f "usebackq tokens=1,* delims==" %%a in (%ENV_FILE%) do (
        if not "%%a"=="" if not "%%a:~0,1%"=="#" set %%a=%%b
    )
)

echo [Service A] PYTHONPATH=%PYTHONPATH%
echo [Service A] 서버 시작 중... (http://localhost:8001)
echo [Service A] API 문서: http://localhost:8001/docs

uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8001
