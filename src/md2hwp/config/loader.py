"""JSON 프리셋 로더 및 설정 병합기."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from md2hwp.config.models import (
    FullConfig,
    StyleConfig,
    NumberingConfig,
    TableTemplateConfig,
    TableStyle,
    DocumentLayoutConfig,
    ReportTemplateConfig,
    MetadataConfig,
)

# 프리셋 디렉토리: 패키지 내 configs/
_CONFIGS_DIR = Path(__file__).resolve().parent.parent.parent.parent / "configs"


class ConfigLoader:
    """JSON 프리셋 로드, 병합 및 사용자 설정 관리."""

    def __init__(self, configs_dir: Optional[Path] = None):
        self.configs_dir = configs_dir or _CONFIGS_DIR

    # ── 프리셋 목록 ──────────────────────────────

    def list_style_presets(self) -> list[str]:
        """사용 가능한 스타일 프리셋 이름 목록."""
        presets_dir = self.configs_dir / "presets"
        if not presets_dir.exists():
            return []
        return [
            p.stem.replace("style_", "")
            for p in presets_dir.glob("style_*.json")
        ]

    def list_numbering_presets(self) -> list[str]:
        """사용 가능한 번호부여 프리셋 이름 목록."""
        presets_dir = self.configs_dir / "presets"
        if not presets_dir.exists():
            return []
        return [
            p.stem.replace("numbering_", "")
            for p in presets_dir.glob("numbering_*.json")
        ]

    def list_table_templates(self) -> list[str]:
        """사용 가능한 표 템플릿 이름 목록."""
        tables_dir = self.configs_dir / "tables"
        if not tables_dir.exists():
            return []
        return [
            p.stem.replace("table_", "")
            for p in tables_dir.glob("table_*.json")
        ]

    def list_report_templates(self) -> list[str]:
        """사용 가능한 보고서 템플릿 이름 목록."""
        templates_dir = self.configs_dir / "templates"
        if not templates_dir.exists():
            return []
        return [p.stem for p in templates_dir.glob("*.json")]

    def list_layout_presets(self) -> list[str]:
        """사용 가능한 문서 규격 프리셋 목록."""
        layouts_dir = self.configs_dir / "layouts"
        if not layouts_dir.exists():
            return []
        return [
            p.stem.replace("layout_", "")
            for p in layouts_dir.glob("layout_*.json")
        ]

    # ── 개별 로드 ──────────────────────────────

    def _load_json(self, path: Path) -> dict:
        """JSON 파일 로드."""
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    def load_style_preset(self, name: str) -> StyleConfig:
        """스타일 프리셋 로드."""
        path = self.configs_dir / "presets" / f"style_{name}.json"
        if not path.exists():
            raise FileNotFoundError(f"스타일 프리셋을 찾을 수 없습니다: {name}")
        data = self._load_json(path)
        return StyleConfig(**data)

    def load_numbering_preset(self, name: str) -> NumberingConfig:
        """번호부여 프리셋 로드."""
        path = self.configs_dir / "presets" / f"numbering_{name}.json"
        if not path.exists():
            raise FileNotFoundError(f"번호부여 프리셋을 찾을 수 없습니다: {name}")
        data = self._load_json(path)
        return NumberingConfig(**data)

    def load_table_template(self, name: str) -> TableStyle:
        """표 템플릿 로드."""
        path = self.configs_dir / "tables" / f"table_{name}.json"
        if not path.exists():
            raise FileNotFoundError(f"표 템플릿을 찾을 수 없습니다: {name}")
        data = self._load_json(path)
        return TableStyle(**data)

    def load_report_template(self, name: str) -> ReportTemplateConfig:
        """보고서 템플릿 로드."""
        path = self.configs_dir / "templates" / f"{name}.json"
        if not path.exists():
            raise FileNotFoundError(f"보고서 템플릿을 찾을 수 없습니다: {name}")
        data = self._load_json(path)
        return ReportTemplateConfig(**data)

    def load_layout_preset(self, name: str) -> DocumentLayoutConfig:
        """문서 규격 프리셋 로드."""
        path = self.configs_dir / "layouts" / f"layout_{name}.json"
        if not path.exists():
            raise FileNotFoundError(f"문서 규격 프리셋을 찾을 수 없습니다: {name}")
        data = self._load_json(path)
        return DocumentLayoutConfig(**data)

    # ── 전체 설정 조합 ──────────────────────────

    def build_config(
        self,
        style_preset: str = "formal",
        numbering_preset: str = "official",
        table_template: str = "default",
        layout_preset: str = "a4_official",
        report_template: Optional[str] = None,
        overrides: Optional[dict] = None,
    ) -> FullConfig:
        """프리셋들을 조합하여 FullConfig 생성.

        Args:
            style_preset: 스타일 프리셋 이름
            numbering_preset: 번호부여 프리셋 이름
            table_template: 표 기본 템플릿 이름
            layout_preset: 문서 규격 프리셋 이름
            report_template: 보고서 템플릿 이름 (옵션)
            overrides: 사용자가 UI에서 수정한 값 (딕셔너리)
        """
        # 각 프리셋 로드 (없으면 기본값 사용)
        try:
            style = self.load_style_preset(style_preset)
        except FileNotFoundError:
            style = StyleConfig()

        try:
            numbering = self.load_numbering_preset(numbering_preset)
        except FileNotFoundError:
            numbering = NumberingConfig()

        try:
            ts = self.load_table_template(table_template)
            table_templates = TableTemplateConfig(
                templates={table_template: ts}, default_template=table_template
            )
        except FileNotFoundError:
            table_templates = TableTemplateConfig()

        try:
            layout = self.load_layout_preset(layout_preset)
        except FileNotFoundError:
            layout = DocumentLayoutConfig()

        report = None
        if report_template:
            try:
                report = self.load_report_template(report_template)
            except FileNotFoundError:
                pass

        config = FullConfig(
            style=style,
            numbering=numbering,
            table_templates=table_templates,
            document_layout=layout,
            report_template=report,
        )

        # 사용자 오버라이드 적용
        if overrides:
            config_dict = config.model_dump()
            _deep_merge(config_dict, overrides)
            config = FullConfig(**config_dict)

        return config

    # ── 저장/불러오기 ──────────────────────────

    def save_user_config(self, config: FullConfig, path: Path) -> None:
        """사용자 설정을 JSON으로 저장."""
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(
                config.model_dump(mode="json"),
                f,
                ensure_ascii=False,
                indent=2,
            )

    def load_user_config(self, path: Path) -> FullConfig:
        """사용자 저장 JSON에서 FullConfig 로드."""
        data = self._load_json(path)
        return FullConfig(**data)


def _deep_merge(base: dict, override: dict) -> None:
    """딕셔너리 깊은 병합 (in-place)."""
    for key, value in override.items():
        if key in base and isinstance(base[key], dict) and isinstance(value, dict):
            _deep_merge(base[key], value)
        else:
            base[key] = value
