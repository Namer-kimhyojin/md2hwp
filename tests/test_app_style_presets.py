from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from md2hwp.config.loader import ConfigLoader


REPO_ROOT = Path(__file__).resolve().parents[1]
APP_PATH = REPO_ROOT / "src" / "md2hwp" / "app.py"
CONFIGS_DIR = REPO_ROOT / "configs"


def _copy_configs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    configs_dir = tmp_path / "configs"
    shutil.copytree(CONFIGS_DIR, configs_dir)
    monkeypatch.setenv("MD2HWP_CONFIGS_DIR", str(configs_dir))
    return configs_dir


def _widget_by_key(widgets, key: str):
    for widget in widgets:
        if widget.key == key:
            return widget
    raise AssertionError(f"widget not found: {key}")


def _run_until_style_editor_ready(app: AppTest, attempts: int = 3) -> None:
    for _ in range(attempts):
        app.run()
        if any(widget.key == "hierarchy_heading1_font_name" for widget in app.text_input):
            return
    raise AssertionError("style editor did not reach a stable state")


def test_style_preset_selector_auto_loads_saved_values(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configs_dir = _copy_configs(tmp_path, monkeypatch)
    loader = ConfigLoader(configs_dir=configs_dir)

    custom_style = loader.load_style_preset("academic")
    custom_style.heading1.font_name = "SelectorFont"
    custom_style.heading1.font_size = 28
    custom_style.heading1.line_spacing = 235
    loader.save_style_preset("selector_linked", custom_style)

    app = AppTest.from_file(str(APP_PATH))
    _run_until_style_editor_ready(app)

    selector = _widget_by_key(app.selectbox, "style_detail_preset_selector")
    heading1_font = _widget_by_key(app.text_input, "hierarchy_heading1_font_name")
    heading1_size = _widget_by_key(app.number_input, "hierarchy_heading1_font_size")
    heading1_line = _widget_by_key(app.number_input, "hierarchy_heading1_line_spacing")

    assert heading1_font.value != "SelectorFont"

    selector.set_value("selector_linked")
    _run_until_style_editor_ready(app)

    selector = _widget_by_key(app.selectbox, "style_detail_preset_selector")
    heading1_font = _widget_by_key(app.text_input, "hierarchy_heading1_font_name")
    heading1_size = _widget_by_key(app.number_input, "hierarchy_heading1_font_size")
    heading1_line = _widget_by_key(app.number_input, "hierarchy_heading1_line_spacing")

    assert selector.value == "selector_linked"
    assert heading1_font.value == "SelectorFont"
    assert heading1_size.value == 28
    assert heading1_line.value == 235


def test_active_style_preset_is_restored_on_new_session(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configs_dir = _copy_configs(tmp_path, monkeypatch)
    loader = ConfigLoader(configs_dir=configs_dir)

    restored_style = loader.load_style_preset("formal")
    restored_style.heading1.font_name = "RestoredFont"
    restored_style.heading1.font_size = 31
    restored_style.heading1.line_spacing = 240
    loader.save_style_preset("restored_style", restored_style)

    ui_state_path = configs_dir / "user" / "ui_state.json"
    ui_state_path.write_text(
        json.dumps(
            {
                "preset_style": "restored_style",
                "active_style_preset": "restored_style",
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    app = AppTest.from_file(str(APP_PATH))
    _run_until_style_editor_ready(app)

    selector = _widget_by_key(app.selectbox, "style_detail_preset_selector")
    heading1_font = _widget_by_key(app.text_input, "hierarchy_heading1_font_name")
    heading1_size = _widget_by_key(app.number_input, "hierarchy_heading1_font_size")
    heading1_line = _widget_by_key(app.number_input, "hierarchy_heading1_line_spacing")

    assert selector.value == "restored_style"
    assert heading1_font.value == "RestoredFont"
    assert heading1_size.value == 31
    assert heading1_line.value == 240
