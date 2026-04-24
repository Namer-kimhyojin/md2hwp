# md2hwp

AI 생성 마크다운 → 보고용 HWPX 변환기

## 설치

```bash
pip install -e .
```

Windows에서 UI까지 한 번에 준비하려면 아래 스크립트를 실행하면 됩니다.

```powershell
.\run-ui.vbs
```

이 스크립트는 Python 3.10 이상을 찾아 `.venv`를 만들고, 필요한 패키지를 설치한 뒤 `md2hwp ui`를 실행합니다.

커맨드 창을 보면서 실행하고 싶다면 `.\run-ui.cmd` 또는 `.\run-ui.ps1`를 사용할 수 있습니다.

## 사용법

### CLI
```bash
md2hwp convert input.md output.hwpx
md2hwp batch ./reports/
md2hwp merge ./chapters/ merged.hwpx
```

### 웹 UI
```bash
md2hwp ui
```

수동으로 실행 환경을 만들려면:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\md2hwp.exe ui
```

## 라이선스
MIT
