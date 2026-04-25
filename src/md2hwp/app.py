"""Streamlit UI for md2hwp.

This UI intentionally uses the same conversion path as CLI
for single conversion: `convert_single(...)`.
"""

from __future__ import annotations

import html
import json
import uuid
from datetime import date
from pathlib import Path

import streamlit as st

from md2hwp.config.loader import ConfigLoader
from md2hwp.config.models import (
    BorderStyle,
    CharStyle,
    FullConfig,
    NumberFormat,
    NumberingLevel,
    TableStyle,
)
from md2hwp.converter.numbering import format_number
from md2hwp.converter.batch import convert_batch, convert_merge, convert_single


TMP_DIR = Path.cwd() / ".md2hwp_tmp"
HIERARCHY_STYLE_FIELDS: list[tuple[str, str]] = [
    ("heading1", "제목 1"),
    ("heading2", "제목 2"),
    ("heading3", "제목 3"),
    ("heading4", "제목 4"),
    ("heading5", "제목 5"),
    ("heading6", "제목 6"),
    ("body", "본문 1"),
    ("body2", "본문 2"),
    ("body3", "본문 3"),
    ("body4", "본문 4"),
]
TABLE_STYLE_FIELDS: list[tuple[str, str]] = [
    ("table_header", "표 헤더"),
    ("table_body", "표 본문"),
    ("caption", "캡션"),
]
OTHER_STYLE_FIELDS: list[tuple[str, str]] = [
    ("blockquote", "인용문"),
    ("code_inline", "인라인 코드"),
    ("code_block", "코드 블록"),
]
ALIGN_OPTIONS = ["left", "center", "right", "justify"]
ALIGN_LABELS = {
    "left": "왼쪽",
    "center": "가운데",
    "right": "오른쪽",
    "justify": "양쪽 맞춤",
}
ALIGN_VALUE_BY_LABEL = {v: k for k, v in ALIGN_LABELS.items()}
NUMBERING_FORMAT_LABELS: dict[NumberFormat, str] = {
    NumberFormat.DECIMAL_DOT: "1. 2. 3.",
    NumberFormat.KOREAN_GA_DOT: "가. 나. 다.",
    NumberFormat.PAREN_DECIMAL: "(1) (2) (3)",
    NumberFormat.PAREN_KOREAN_GA: "(가) (나) (다)",
    NumberFormat.DECIMAL_PAREN: "1) 2) 3)",
    NumberFormat.KOREAN_GA_PAREN: "가) 나) 다)",
    NumberFormat.CIRCLED_DECIMAL: "① ② ③",
    NumberFormat.LOWER_ALPHA: "a. b. c.",
    NumberFormat.UPPER_ALPHA: "A. B. C.",
    NumberFormat.LOWER_ROMAN: "i. ii. iii.",
    NumberFormat.UPPER_ROMAN: "I. II. III.",
    NumberFormat.BULLET_HYPHEN: "-",
    NumberFormat.BULLET_DOT: "·",
    NumberFormat.BULLET_ARROW: "→",
}
PAPER_SIZE_MM: dict[str, tuple[float, float]] = {
    "A3": (297.0, 420.0),
    "A4": (210.0, 297.0),
    "B5": (182.0, 257.0),
    "Letter": (215.9, 279.4),
    "Legal": (215.9, 355.6),
}
ORIENTATION_LABEL_TO_VALUE = {"세로": "portrait", "가로": "landscape"}
ORIENTATION_VALUE_TO_LABEL = {value: label for label, value in ORIENTATION_LABEL_TO_VALUE.items()}
H_ALIGN_LABELS = {"left": "왼쪽", "center": "가운데", "right": "오른쪽"}
V_ALIGN_LABELS = {"top": "위쪽", "center": "가운데", "bottom": "아래쪽"}
BORDER_TYPE_LABELS = {
    "solid": "실선",
    "dashed": "파선",
    "dotted": "점선",
    "double": "이중선",
    "none": "없음",
}
PAPER_SIZE_LABELS = {
    "A3": "A3",
    "A4": "A4",
    "B5": "B5",
    "Letter": "Letter(미국)",
    "Legal": "Legal(미국)",
}
CONVERT_MODE_LABEL_TO_VALUE = {"단일 변환": "single", "일괄 변환": "batch", "병합 변환": "merge"}
SORT_KEY_LABEL_TO_VALUE = {"파일명순": "name", "수정일순": "modified"}
NUMBERING_MODE_LABEL_TO_VALUE = {
    "기존 문서 넘버링 유지": "preserve",
    "자동 넘버링 부여": "auto",
    "HWP 개요 스타일 사용": "outline",
}
NUMBERING_MODE_VALUE_TO_LABEL = {value: label for label, value in NUMBERING_MODE_LABEL_TO_VALUE.items()}
PRESET_STATE_KEYS = ("preset_style", "preset_numbering", "preset_table_template", "preset_layout")
ACTIVE_STYLE_PRESET_KEY = "_active_style_preset"
PRESET_STATE_RESTORED_KEY = "_preset_state_restored"


def _default_user_config_path(loader: ConfigLoader) -> Path:
    return loader.configs_dir / "user" / "default_config.json"


def _preset_state_path(loader: ConfigLoader) -> Path:
    return loader.configs_dir / "user" / "ui_state.json"


def _restore_preset_state(loader: ConfigLoader) -> None:
    if st.session_state.get(PRESET_STATE_RESTORED_KEY):
        return

    path = _preset_state_path(loader)
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except Exception:
            data = {}

        for key in PRESET_STATE_KEYS:
            value = data.get(key)
            if isinstance(value, str) and value:
                st.session_state.setdefault(key, value)

        active_style_preset = data.get("active_style_preset")
        if isinstance(active_style_preset, str) and active_style_preset:
            st.session_state.setdefault(ACTIVE_STYLE_PRESET_KEY, active_style_preset)

    st.session_state[PRESET_STATE_RESTORED_KEY] = True


def _persist_preset_state(loader: ConfigLoader) -> None:
    payload = {
        key: value
        for key in PRESET_STATE_KEYS
        if isinstance((value := st.session_state.get(key)), str) and value
    }
    active_style_preset = st.session_state.get(ACTIVE_STYLE_PRESET_KEY)
    if isinstance(active_style_preset, str) and active_style_preset:
        payload["active_style_preset"] = active_style_preset

    path = _preset_state_path(loader)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _clear_active_style_preset(loader: ConfigLoader) -> None:
    st.session_state.pop(ACTIVE_STYLE_PRESET_KEY, None)
    _persist_preset_state(loader)


def _apply_style_preset(
    config: FullConfig,
    loader: ConfigLoader,
    preset_name: str,
) -> None:
    config.style = loader.load_style_preset(preset_name)
    st.session_state.config = config
    st.session_state[ACTIVE_STYLE_PRESET_KEY] = preset_name
    _persist_preset_state(loader)


def _init_config(loader: ConfigLoader) -> FullConfig:
    if "config" not in st.session_state:
        default_config_path = _default_user_config_path(loader)
        if default_config_path.exists():
            try:
                loaded = loader.load_user_config(default_config_path)
                loaded.report_template = None
                st.session_state.config = loaded
            except Exception as exc:
                st.session_state["_default_config_load_error"] = f"기본값 로드 실패: {exc}"
                st.session_state.config = loader.build_config(
                    style_preset="formal",
                    numbering_preset="official",
                    report_template=None,
                )
        else:
            st.session_state.config = loader.build_config(
                style_preset="formal",
                numbering_preset="official",
                report_template=None,
            )

        initial_style_preset = (
            st.session_state.get(ACTIVE_STYLE_PRESET_KEY)
            or st.session_state.get("preset_style")
        )
        if isinstance(initial_style_preset, str) and initial_style_preset:
            try:
                st.session_state.config.style = loader.load_style_preset(initial_style_preset)
                st.session_state[ACTIVE_STYLE_PRESET_KEY] = initial_style_preset
            except FileNotFoundError:
                st.session_state.pop(ACTIVE_STYLE_PRESET_KEY, None)
    return st.session_state.config


def _sync_sidebar_select_state(key: str, options: list[str], fallback: str) -> None:
    if not options:
        return
    current = st.session_state.get(key)
    if current in options:
        return
    st.session_state[key] = fallback if fallback in options else options[0]


def _queue_sidebar_selection_sync(key: str, value: str) -> None:
    st.session_state[f"_pending_sidebar_{key}"] = value


def _apply_pending_sidebar_selection_sync() -> None:
    sidebar_keys = ("preset_style", "preset_numbering", "preset_table_template", "preset_layout")
    for key in sidebar_keys:
        pending_key = f"_pending_sidebar_{key}"
        if pending_key in st.session_state:
            st.session_state[key] = st.session_state.pop(pending_key)


def _queue_widget_state_sync(key: str, value) -> None:
    st.session_state[f"_pending_widget_{key}"] = value


def _apply_pending_widget_state_sync(key: str) -> None:
    pending_key = f"_pending_widget_{key}"
    if pending_key in st.session_state:
        st.session_state[key] = st.session_state.pop(pending_key)


def _apply_presets(loader: ConfigLoader) -> None:
    _apply_pending_sidebar_selection_sync()

    notice = st.session_state.pop("_preset_save_message", None)
    if notice:
        st.sidebar.success(notice)
    default_notice = st.session_state.pop("_default_save_message", None)
    if default_notice:
        st.sidebar.success(default_notice)
    default_load_error = st.session_state.pop("_default_config_load_error", None)
    if default_load_error:
        st.sidebar.warning(default_load_error)

    style_presets = loader.list_style_presets() or ["formal", "modern", "academic"]
    numbering_presets = loader.list_numbering_presets() or ["official", "academic"]
    table_presets = loader.list_table_templates() or ["default", "official", "striped", "grid", "minimal", "borderless"]
    layout_presets = loader.list_layout_presets() or ["a4_official"]

    _sync_sidebar_select_state("preset_style", style_presets, style_presets[0])
    _sync_sidebar_select_state("preset_numbering", numbering_presets, numbering_presets[0])
    _sync_sidebar_select_state("preset_table_template", table_presets, table_presets[0])
    _sync_sidebar_select_state("preset_layout", layout_presets, layout_presets[0])

    st.sidebar.markdown("### 기본값 프리셋")
    style = st.sidebar.selectbox("문장 스타일 프리셋", style_presets, key="preset_style")
    numbering = st.sidebar.selectbox("넘버링 프리셋", numbering_presets, key="preset_numbering")
    table_template = st.sidebar.selectbox("표 스타일 프리셋", table_presets, key="preset_table_template")
    layout = st.sidebar.selectbox("문서 속성 프리셋", layout_presets, key="preset_layout")

    if st.sidebar.button("선택 항목 적용", use_container_width=True):
        st.session_state.config = loader.build_config(
            style_preset=style,
            numbering_preset=numbering,
            table_template=table_template,
            layout_preset=layout,
            report_template=None,
        )
        st.session_state[ACTIVE_STYLE_PRESET_KEY] = style
        _queue_widget_state_sync("style_detail_preset_selector", style)
        _clear_all_widget_states()
        _persist_preset_state(loader)
        st.sidebar.success("프리셋 적용 완료")

    st.sidebar.markdown("#### 기본값 저장")
    if st.sidebar.button("현재 설정을 기본값으로 저장", key="save_default_config_btn", use_container_width=True):
        try:
            config_to_save = st.session_state.config.model_copy(deep=True)
            config_to_save.report_template = None
            loader.save_user_config(config_to_save, _default_user_config_path(loader))
            st.session_state["_default_save_message"] = "전체 설정 기본값 저장 완료"
            st.rerun()
        except Exception as exc:
            st.sidebar.error(f"기본값 저장 실패: {exc}")


def _load_config_from_upload(uploaded_file, loader: ConfigLoader) -> bool:
    try:
        data = json.loads(uploaded_file.read().decode("utf-8"))
        st.session_state.config = FullConfig(**data)
        st.session_state.config.report_template = None
        _clear_all_widget_states()
        _clear_active_style_preset(loader)
        st.session_state.raw_config_text = st.session_state.config.model_dump_json(indent=2)
        st.success("설정 JSON을 불러왔습니다.")
        return True
    except Exception as exc:
        st.error(f"설정 JSON 불러오기 실패: {exc}")
        return False


def _single_convert_bytes(md_text: str, original_name: str, config: FullConfig) -> tuple[str, bytes]:
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    stem = Path(original_name).stem or "output"
    token = uuid.uuid4().hex[:8]

    input_path = TMP_DIR / f"{stem}_{token}.md"
    output_path = TMP_DIR / f"{stem}_{token}.hwpx"

    try:
        input_path.write_text(md_text, encoding="utf-8")
        result_path = convert_single(input_path, output_path, config)
        return f"{stem}.hwpx", result_path.read_bytes()
    finally:
        input_path.unlink(missing_ok=True)
        output_path.unlink(missing_ok=True)


def _set_widget_state(key: str, value) -> None:
    if key not in st.session_state:
        st.session_state[key] = value


def _sync_save_name_with_selected_preset(
    tracker_key: str,
    selected_preset: str,
    save_name_key: str,
) -> None:
    """Sync save-name input with preset selector when selector value changes."""
    previous = st.session_state.get(tracker_key)
    if previous != selected_preset:
        st.session_state[save_name_key] = selected_preset
        st.session_state[tracker_key] = selected_preset
        return
    if save_name_key not in st.session_state:
        st.session_state[save_name_key] = selected_preset


def _clear_style_widget_states() -> None:
    """스타일 탭 위젯 세션 키 초기화 (스타일 프리셋 교체 시)."""
    for key in list(st.session_state.keys()):
        if key.startswith(
            (
                "hierarchy_",
                "table_text_",
                "other_",
                "style_detail_",
            )
        ):
            del st.session_state[key]
        elif key in {"raw_config_text"}:
            del st.session_state[key]


def _clear_layout_widget_states() -> None:
    """레이아웃 탭 위젯 세션 키 초기화 (레이아웃 프리셋 교체 시)."""
    for key in list(st.session_state.keys()):
        if key.startswith(("doc_layout_", "table_template_")):
            del st.session_state[key]


def _clear_numbering_widget_states() -> None:
    """넘버링 탭 위젯 세션 키 초기화 (넘버링 프리셋 교체 시)."""
    _skip = {
        "numbering_load_btn", "numbering_save_btn",
        "numbering_delete_btn", "numbering_delete_confirm",
        "numbering_save_name", "numbering_selected_tracker",
        "numbering_preset_selector",
    }
    for key in list(st.session_state.keys()):
        if key.startswith("numbering_") and key not in _skip:
            del st.session_state[key]


def _clear_all_widget_states() -> None:
    """전체 탭 위젯 세션 키 초기화 (전체 config 교체 시)."""
    _clear_style_widget_states()
    _clear_layout_widget_states()
    _clear_numbering_widget_states()


def _render_char_style_editor(style: CharStyle, key_prefix: str, title: str, show_spacing: bool = True, show_indent: bool = True) -> None:
    st.markdown(f"### {title}")

    st.markdown("#### 글자 속성")
    col_font, col_size, col_color = st.columns(3)
    key_font_name = f"{key_prefix}_font_name"
    _set_widget_state(key_font_name, style.font_name)
    style.font_name = col_font.text_input("폰트명", key=key_font_name)

    key_font_size = f"{key_prefix}_font_size"
    _set_widget_state(key_font_size, float(style.font_size))
    style.font_size = float(
        col_size.number_input("크기 (pt)", min_value=6.0, max_value=72.0, step=0.5, key=key_font_size)
    )

    key_color = f"{key_prefix}_color"
    _set_widget_state(key_color, style.color)
    style.color = col_color.color_picker("글자색", key=key_color)

    col_weight, col_width, col_spacing = st.columns(3)
    key_bold = f"{key_prefix}_bold"
    _set_widget_state(key_bold, style.bold)
    style.bold = col_weight.checkbox("굵게", key=key_bold)

    key_italic = f"{key_prefix}_italic"
    _set_widget_state(key_italic, style.italic)
    style.italic = col_weight.checkbox("기울임", key=key_italic)

    key_underline = f"{key_prefix}_underline"
    _set_widget_state(key_underline, style.underline)
    style.underline = col_weight.checkbox("밑줄", key=key_underline)

    key_char_width = f"{key_prefix}_char_width"
    _set_widget_state(key_char_width, int(style.char_width))
    style.char_width = int(
        col_width.number_input("장평 (%)", min_value=50, max_value=200, step=1, key=key_char_width)
    )

    key_letter_spacing = f"{key_prefix}_letter_spacing"
    _set_widget_state(key_letter_spacing, int(style.letter_spacing))
    style.letter_spacing = int(
        col_spacing.number_input("자간 (%)", min_value=-50, max_value=50, step=1, key=key_letter_spacing)
    )

    st.markdown("#### 문단 속성")
    if show_indent:
        col_line, col_align, col_indent, col_hanging = st.columns(4)
    else:
        col_line, col_align = st.columns(2)

    key_line_spacing = f"{key_prefix}_line_spacing"
    _set_widget_state(key_line_spacing, int(style.line_spacing))
    style.line_spacing = int(
        col_line.number_input("줄간격 (%)", min_value=100, max_value=300, step=1, key=key_line_spacing)
    )

    current_align_label = ALIGN_LABELS.get(style.align, ALIGN_LABELS["left"])
    key_align = f"{key_prefix}_align"
    _set_widget_state(key_align, current_align_label)
    selected_align_label = col_align.selectbox(
        "정렬",
        list(ALIGN_LABELS.values()),
        key=key_align,
    )
    style.align = ALIGN_VALUE_BY_LABEL[selected_align_label]

    if show_indent:
        key_left_indent = f"{key_prefix}_left_indent"
        _set_widget_state(key_left_indent, float(style.left_indent))
        style.left_indent = float(
            col_indent.number_input("왼쪽 들여쓰기 (mm)", min_value=0.0, max_value=50.0, step=0.5, key=key_left_indent)
        )

        key_first_line_indent = f"{key_prefix}_first_line_indent"
        _set_widget_state(key_first_line_indent, float(style.first_line_indent))
        style.first_line_indent = float(
            col_hanging.number_input("첫 줄 들여쓰기/내어쓰기 (mm)", min_value=-50.0, max_value=50.0, step=0.5, key=key_first_line_indent)
        )

    if show_spacing:
        col_before, col_after, col_bg = st.columns(3)
    else:
        col_bg = st.columns(1)[0]

    if show_spacing:
        key_space_before = f"{key_prefix}_space_before"
        _set_widget_state(key_space_before, float(style.space_before))
        style.space_before = float(
            col_before.number_input("문단 위 간격 (pt)", min_value=0.0, max_value=200.0, step=0.5, key=key_space_before)
        )

        key_space_after = f"{key_prefix}_space_after"
        _set_widget_state(key_space_after, float(style.space_after))
        style.space_after = float(
            col_after.number_input("문단 아래 간격 (pt)", min_value=0.0, max_value=200.0, step=0.5, key=key_space_after)
        )

    key_bg_enabled = f"{key_prefix}_bg_enabled"
    _set_widget_state(key_bg_enabled, style.background_color is not None)
    bg_enabled = col_bg.checkbox("배경색 사용", key=key_bg_enabled)
    if bg_enabled:
        key_bg_color = f"{key_prefix}_bg_color"
        _set_widget_state(key_bg_color, style.background_color or "#FFFFFF")
        style.background_color = col_bg.color_picker("배경색", key=key_bg_color)
    else:
        style.background_color = None


def _get_active_table_template(config: FullConfig) -> tuple[str, TableStyle]:
    templates = config.table_templates.templates
    default_name = config.table_templates.default_template
    if default_name in templates:
        return default_name, templates[default_name]

    if templates:
        name = next(iter(templates.keys()))
        config.table_templates.default_template = name
        return name, templates[name]

    default = TableStyle(name="default")
    config.table_templates.templates["default"] = default
    config.table_templates.default_template = "default"
    return "default", default


def _pt_to_px(value_pt: float) -> float:
    return max(0.1, float(value_pt) * (96.0 / 72.0))


def _mm_to_px(value_mm: float) -> float:
    return max(0.0, float(value_mm) * 3.7795)


def _css_border(style: BorderStyle | None) -> str:
    if style is None or style.type == "none":
        return "none"
    border_type = {
        "solid": "solid",
        "dashed": "dashed",
        "dotted": "dotted",
        "double": "double",
    }.get(style.type, "solid")
    return f"{_pt_to_px(style.width):.2f}px {border_type} {style.color}"


def _table_align_css(align: str) -> str:
    if align == "center":
        return "margin-left:auto; margin-right:auto;"
    if align == "right":
        return "margin-left:auto; margin-right:0;"
    return "margin-left:0; margin-right:auto;"


def _vertical_align_css(align: str) -> str:
    if align == "top":
        return "top"
    if align == "bottom":
        return "bottom"
    return "middle"


def _resolve_preview_width_css(template: TableStyle) -> tuple[str, str]:
    if template.fit_to_column:
        width = max(30, min(100, int(template.width_percent)))
        return f"{width}%", f"단 폭 기준 {width}%"
    fixed_mm = float(template.fixed_width_mm or 120.0)
    fixed_px = _mm_to_px(fixed_mm)
    return f"min(100%, {fixed_px:.0f}px)", f"고정 폭 {fixed_mm:.1f} mm"


def _render_table_template_preview(template: TableStyle) -> None:
    st.markdown("#### 미리보기")

    outer_border = template.outer_border_style or template.border_style
    inner_border = template.inner_border_style or template.border_style
    header_bottom = template.header_style.border_bottom

    header_bg = "transparent" if template.header_style.background_color == "transparent" else template.header_style.background_color
    body_bg = "transparent" if template.body_style.background_color == "transparent" else template.body_style.background_color
    alt_bg = template.alternate_row_color

    width_css, width_label = _resolve_preview_width_css(template)
    table_style = (
        f"border-collapse:collapse;"
        f"width:{width_css};"
        f"{_table_align_css(template.table_align)}"
        f"border:{_css_border(outer_border)};"
        f"table-layout:fixed;"
        f"font-size:13px;"
    )

    cell_padding_px = _mm_to_px(template.cell_padding_mm)
    header_height_px = _mm_to_px(template.header_row_height_mm) if template.header_row_height_mm is not None else 0.0
    body_height_px = _mm_to_px(template.body_row_height_mm) if template.body_row_height_mm is not None else 0.0

    common_header_cell_style = [
        f"border:{_css_border(inner_border)}",
        f"background:{header_bg}",
        f"color:{template.header_style.font_color}",
        f"text-align:{template.header_style.align}",
        f"vertical-align:{_vertical_align_css(template.header_style.vertical_align)}",
        f"font-weight:{700 if template.header_style.bold else 400}",
        f"padding:{cell_padding_px:.1f}px",
    ]
    if header_height_px > 0:
        common_header_cell_style.append(f"height:{header_height_px:.1f}px")
    if header_bottom is not None:
        common_header_cell_style.append(f"border-bottom:{_css_border(header_bottom)}")

    def body_cell_style(row_idx: int) -> str:
        background = body_bg
        if alt_bg and row_idx % 2 == 1:
            background = alt_bg
        styles = [
            f"border:{_css_border(inner_border)}",
            f"background:{background}",
            f"color:{template.body_style.font_color}",
            f"text-align:{template.body_style.align}",
            f"vertical-align:{_vertical_align_css(template.body_style.vertical_align)}",
            f"font-weight:{700 if template.body_style.bold else 400}",
            f"padding:{cell_padding_px:.1f}px",
        ]
        if body_height_px > 0:
            styles.append(f"height:{body_height_px:.1f}px")
        return "; ".join(styles)

    headers = ["항목", "설명", "비고"]
    body_rows = [
        ["데이터", "품질 지표 및 소스 현황", "기본 행"],
        ["보안", "접근 권한 및 감사 로그", "교차 행"],
    ]

    header_html = "".join(
        f"<th style=\"{'; '.join(common_header_cell_style)}\">{html.escape(cell)}</th>"
        for cell in headers
    )
    body_html = ""
    for idx, row in enumerate(body_rows):
        row_cells = "".join(
            f"<td style=\"{body_cell_style(idx)}\">{html.escape(cell)}</td>"
            for cell in row
        )
        body_html += f"<tr>{row_cells}</tr>"

    st.caption(
        f"폭 모드: {width_label} | 정렬: {H_ALIGN_LABELS.get(template.table_align, template.table_align)} | 셀 여백: {template.cell_padding_mm:.1f} mm"
    )
    st.markdown(
        (
            "<div style=\"width:100%; overflow-x:auto; padding:8px; border:1px solid #E5E7EB; border-radius:8px;\">"
            f"<table style=\"{table_style}\">"
            f"<thead><tr>{header_html}</tr></thead>"
            f"<tbody>{body_html}</tbody>"
            "</table>"
            "</div>"
        ),
        unsafe_allow_html=True,
    )


def _render_table_template_editor(config: FullConfig, loader: ConfigLoader) -> None:
    st.markdown("### 표 템플릿 (모양/크기)")
    st.caption("크기/정렬/테두리/배경/셀 여백/행 높이까지 템플릿으로 지정할 수 있습니다.")

    template_presets = loader.list_table_templates() or ["default", "official", "striped", "grid", "minimal", "borderless"]
    table_selector_key = "table_template_preset"
    _apply_pending_widget_state_sync(table_selector_key)
    _sync_sidebar_select_state(
        table_selector_key,
        template_presets,
        st.session_state.get("preset_table_template", template_presets[0]),
    )

    col_select, col_name = st.columns([3, 2])
    preset_name = col_select.selectbox("템플릿 프리셋", template_presets, key=table_selector_key)
    key_table_save_name = "table_template_save_name"
    _sync_save_name_with_selected_preset(
        tracker_key="table_template_selected_tracker",
        selected_preset=preset_name,
        save_name_key=key_table_save_name,
    )
    table_save_name = col_name.text_input("저장 이름", key=key_table_save_name, placeholder="표_프리셋_이름")

    col_load, col_save, col_delete, col_confirm = st.columns([1, 1, 1, 2])
    if col_load.button("불러오기", key="load_table_template_preset", use_container_width=True):
        try:
            loaded = loader.load_table_template(preset_name)
            config.table_templates.templates[loaded.name] = loaded
            config.table_templates.default_template = loaded.name
            _queue_sidebar_selection_sync("preset_table_template", loaded.name)
            _queue_widget_state_sync(table_selector_key, loaded.name)
            st.success(f"'{loaded.name}' 템플릿을 불러왔습니다.")
            st.rerun()
        except Exception as exc:
            st.error(f"템플릿 로드 실패: {exc}")

    if col_save.button("저장", key="save_table_template_preset", use_container_width=True):
        active_name, active_template = _get_active_table_template(config)
        raw_name = table_save_name.strip() or active_name
        try:
            saved_name = loader.save_table_template(raw_name, active_template)
            loaded = loader.load_table_template(saved_name)
            config.table_templates.templates[saved_name] = loaded
            config.table_templates.default_template = saved_name
            _queue_sidebar_selection_sync("preset_table_template", saved_name)
            _queue_widget_state_sync(table_selector_key, saved_name)
            st.success(f"'{saved_name}' 표 템플릿을 저장했습니다.")
            st.rerun()
        except Exception as exc:
            st.error(f"표 템플릿 저장 실패: {exc}")

    delete_confirm = col_confirm.checkbox("삭제 확인", key="table_template_delete_confirm")
    if col_delete.button("삭제", key="delete_table_template_preset", use_container_width=True):
        if not delete_confirm:
            st.warning("삭제 확인을 체크한 뒤 다시 눌러주세요.")
        else:
            try:
                loader.delete_table_template(preset_name)
                config.table_templates.templates.pop(preset_name, None)
                remaining = loader.list_table_templates() or ["default", "official", "striped", "grid", "minimal", "borderless"]
                fallback = remaining[0]
                _queue_sidebar_selection_sync("preset_table_template", fallback)
                _queue_widget_state_sync(table_selector_key, fallback)
                if config.table_templates.default_template == preset_name:
                    config.table_templates.default_template = fallback
                st.success(f"'{preset_name}' 표 템플릿을 삭제했습니다.")
                st.rerun()
            except Exception as exc:
                st.error(f"표 템플릿 삭제 실패: {exc}")

    active_name, template = _get_active_table_template(config)

    st.markdown("#### 크기 및 배치")
    col_align, col_fit = st.columns(2)

    key_table_align = "table_template_table_align"
    _set_widget_state(key_table_align, template.table_align)
    template.table_align = col_align.selectbox(
        "표 정렬",
        list(H_ALIGN_LABELS.keys()),
        format_func=lambda value: H_ALIGN_LABELS[value],
        key=key_table_align,
    )

    key_fit = "table_template_fit_to_column"
    _set_widget_state(key_fit, bool(template.fit_to_column))
    template.fit_to_column = col_fit.checkbox("단 폭에 맞춤", key=key_fit)

    col_width, col_fixed, _ = st.columns(3)
    key_width_percent = "table_template_width_percent"
    _set_widget_state(key_width_percent, int(template.width_percent))
    template.width_percent = int(
        col_width.number_input(
            "폭 비율 (%)",
            min_value=30,
            max_value=100,
            step=1,
            key=key_width_percent,
            disabled=not template.fit_to_column,
        )
    )
    key_fixed_enabled = "table_template_fixed_width_enabled"
    _set_widget_state(key_fixed_enabled, template.fixed_width_mm is not None)
    fixed_enabled = col_fixed.checkbox("고정 폭 사용", key=key_fixed_enabled, disabled=template.fit_to_column)
    if template.fit_to_column:
        template.fixed_width_mm = None
    elif fixed_enabled:
        key_fixed_width = "table_template_fixed_width_mm"
        _set_widget_state(key_fixed_width, float(template.fixed_width_mm or 120.0))
        template.fixed_width_mm = float(
            col_fixed.number_input(
                "고정 폭 (mm)",
                min_value=30.0,
                max_value=400.0,
                step=1.0,
                key=key_fixed_width,
            )
        )
    else:
        template.fixed_width_mm = None

    col_padding, col_hh, col_bh = st.columns(3)
    key_cell_padding = "table_template_cell_padding_mm"
    _set_widget_state(key_cell_padding, float(template.cell_padding_mm))
    template.cell_padding_mm = float(
        col_padding.number_input(
            "셀 안쪽 여백 (mm)",
            min_value=0.0,
            max_value=10.0,
            step=0.5,
            key=key_cell_padding,
        )
    )

    key_hh_enabled = "table_template_header_height_enabled"
    _set_widget_state(key_hh_enabled, template.header_row_height_mm is not None)
    hh_enabled = col_hh.checkbox("헤더 행 높이 지정", key=key_hh_enabled)
    if hh_enabled:
        key_hh_value = "table_template_header_height_mm"
        _set_widget_state(key_hh_value, float(template.header_row_height_mm or 8.0))
        template.header_row_height_mm = float(
            col_hh.number_input(
                "헤더 행 높이 (mm)",
                min_value=3.0,
                max_value=80.0,
                step=0.5,
                key=key_hh_value,
            )
        )
    else:
        template.header_row_height_mm = None

    key_bh_enabled = "table_template_body_height_enabled"
    _set_widget_state(key_bh_enabled, template.body_row_height_mm is not None)
    bh_enabled = col_bh.checkbox("본문 행 높이 지정", key=key_bh_enabled)
    if bh_enabled:
        key_bh_value = "table_template_body_height_mm"
        _set_widget_state(key_bh_value, float(template.body_row_height_mm or 7.0))
        template.body_row_height_mm = float(
            col_bh.number_input(
                "본문 행 높이 (mm)",
                min_value=3.0,
                max_value=80.0,
                step=0.5,
                key=key_bh_value,
            )
        )
    else:
        template.body_row_height_mm = None

    st.markdown("#### 테두리")
    st.caption("기본 테두리를 먼저 설정하고, 필요하면 외곽/내부를 개별로 덮어쓸 수 있습니다.")
    border_types = list(BORDER_TYPE_LABELS.keys())
    col_type, col_size, col_color = st.columns(3)
    key_border_type = "table_template_border_type"
    _set_widget_state(key_border_type, template.border_style.type)
    template.border_style.type = col_type.selectbox(
        "기본 테두리 종류",
        border_types,
        format_func=lambda value: BORDER_TYPE_LABELS[value],
        key=key_border_type,
    )

    key_border_width = "table_template_border_width"
    _set_widget_state(key_border_width, float(template.border_style.width))
    template.border_style.width = float(
        col_size.number_input("기본 테두리 두께 (pt)", min_value=0.0, max_value=5.0, step=0.1, key=key_border_width)
    )

    key_border_color = "table_template_border_color"
    _set_widget_state(key_border_color, template.border_style.color)
    template.border_style.color = col_color.color_picker("기본 테두리 색", key=key_border_color)

    st.markdown("##### 외곽/내부 테두리 개별 지정 (선택)")
    col_outer, col_inner = st.columns(2)

    key_outer_enabled = "table_template_outer_border_enabled"
    _set_widget_state(key_outer_enabled, template.outer_border_style is not None)
    outer_enabled = col_outer.checkbox("외곽 테두리 개별 지정", key=key_outer_enabled)
    if outer_enabled:
        if template.outer_border_style is None:
            template.outer_border_style = BorderStyle(**template.border_style.model_dump())
        outer = template.outer_border_style
        key_outer_type = "table_template_outer_border_type"
        key_outer_width = "table_template_outer_border_width"
        key_outer_color = "table_template_outer_border_color"
        _set_widget_state(key_outer_type, outer.type)
        _set_widget_state(key_outer_width, float(outer.width))
        _set_widget_state(key_outer_color, outer.color)
        outer.type = col_outer.selectbox(
            "외곽 선 종류",
            border_types,
            format_func=lambda value: BORDER_TYPE_LABELS[value],
            key=key_outer_type,
        )
        outer.width = float(col_outer.number_input("외곽 선 두께 (pt)", min_value=0.0, max_value=5.0, step=0.1, key=key_outer_width))
        outer.color = col_outer.color_picker("외곽 선 색", key=key_outer_color)
    else:
        template.outer_border_style = None

    key_inner_enabled = "table_template_inner_border_enabled"
    _set_widget_state(key_inner_enabled, template.inner_border_style is not None)
    inner_enabled = col_inner.checkbox("내부 테두리 개별 지정", key=key_inner_enabled)
    if inner_enabled:
        if template.inner_border_style is None:
            template.inner_border_style = BorderStyle(**template.border_style.model_dump())
        inner = template.inner_border_style
        key_inner_type = "table_template_inner_border_type"
        key_inner_width = "table_template_inner_border_width"
        key_inner_color = "table_template_inner_border_color"
        _set_widget_state(key_inner_type, inner.type)
        _set_widget_state(key_inner_width, float(inner.width))
        _set_widget_state(key_inner_color, inner.color)
        inner.type = col_inner.selectbox(
            "내부 선 종류",
            border_types,
            format_func=lambda value: BORDER_TYPE_LABELS[value],
            key=key_inner_type,
        )
        inner.width = float(col_inner.number_input("내부 선 두께 (pt)", min_value=0.0, max_value=5.0, step=0.1, key=key_inner_width))
        inner.color = col_inner.color_picker("내부 선 색", key=key_inner_color)
    else:
        template.inner_border_style = None

    key_hide_sides = "table_template_hide_outer_side_borders"
    _set_widget_state(key_hide_sides, bool(template.hide_outer_side_borders))
    template.hide_outer_side_borders = st.checkbox(
        "외곽 좌·우 테두리 숨기기",
        key=key_hide_sides,
        help="표의 왼쪽·오른쪽 외곽선을 투명하게 처리합니다.",
    )

    st.markdown("#### 표 동작 옵션")
    tbl_opt_cols = st.columns(2)

    key_single_line = "table_template_cell_single_line"
    _set_widget_state(key_single_line, bool(template.cell_single_line))
    template.cell_single_line = tbl_opt_cols[0].checkbox(
        "셀 텍스트 한 줄 표현",
        key=key_single_line,
        help="셀 안에서 줄바꿈을 하지 않고 한 줄로 표시합니다.",
    )

    key_repeat_header = "table_template_repeat_header"
    _set_widget_state(key_repeat_header, bool(template.repeat_header))
    template.repeat_header = tbl_opt_cols[1].checkbox(
        "헤더 행 반복",
        key=key_repeat_header,
        help="표가 페이지를 넘어갈 때 첫 번째 행(헤더)을 각 페이지에서 반복합니다.",
    )

    key_page_break = "table_template_page_break_by_cell"
    _set_widget_state(key_page_break, bool(template.page_break_by_cell))
    template.page_break_by_cell = tbl_opt_cols[0].checkbox(
        "셀 단위 페이지 분할",
        key=key_page_break,
        help="표가 페이지를 넘어갈 때 셀 단위로 분리합니다. 해제하면 페이지 단위로 분리됩니다.",
    )

    key_treat_as_char = "table_template_treat_as_char"
    _set_widget_state(key_treat_as_char, bool(template.treat_as_char))
    template.treat_as_char = tbl_opt_cols[1].checkbox(
        "표를 글자처럼 취급",
        key=key_treat_as_char,
        help="표를 인라인 개체로 취급합니다. 해제하면 플로팅(유동) 배치가 됩니다.",
    )

    cell_tabs = st.tabs(["헤더 행", "본문 행"])
    with cell_tabs[0]:
        st.markdown("#### 헤더 행 스타일")
        col_bg, col_font, col_align, col_valign = st.columns(4)
        key_header_bg_transparent = "table_template_header_bg_transparent"
        _set_widget_state(key_header_bg_transparent, template.header_style.background_color == "transparent")
        header_bg_transparent = col_bg.checkbox("배경 투명", key=key_header_bg_transparent)
        if header_bg_transparent:
            template.header_style.background_color = "transparent"
        else:
            key_header_bg = "table_template_header_bg"
            current_header_bg = template.header_style.background_color
            if current_header_bg == "transparent":
                current_header_bg = "#FFFFFF"
            _set_widget_state(key_header_bg, current_header_bg)
            template.header_style.background_color = col_bg.color_picker("배경색", key=key_header_bg)

        key_header_font = "table_template_header_font"
        _set_widget_state(key_header_font, template.header_style.font_color)
        template.header_style.font_color = col_font.color_picker("글자색", key=key_header_font)

        key_header_align = "table_template_header_align"
        _set_widget_state(key_header_align, template.header_style.align)
        template.header_style.align = col_align.selectbox(
            "정렬",
            list(H_ALIGN_LABELS.keys()),
            format_func=lambda value: H_ALIGN_LABELS[value],
            key=key_header_align,
        )

        key_header_valign = "table_template_header_valign"
        _set_widget_state(key_header_valign, template.header_style.vertical_align)
        template.header_style.vertical_align = col_valign.selectbox(
            "세로 정렬",
            list(V_ALIGN_LABELS.keys()),
            format_func=lambda value: V_ALIGN_LABELS[value],
            key=key_header_valign,
        )

        key_header_bold = "table_template_header_bold"
        _set_widget_state(key_header_bold, template.header_style.bold)
        template.header_style.bold = st.checkbox("헤더 굵게", key=key_header_bold)

        st.markdown("##### 헤더 하단선 (선택)")
        key_header_bottom_enabled = "table_template_header_bottom_enabled"
        _set_widget_state(key_header_bottom_enabled, template.header_style.border_bottom is not None)
        header_bottom_enabled = st.checkbox("헤더 하단선 사용", key=key_header_bottom_enabled)
        if header_bottom_enabled:
            if template.header_style.border_bottom is None:
                template.header_style.border_bottom = BorderStyle(type="solid", width=1.2, color="#000000")
            bottom = template.header_style.border_bottom
            bcol_type, bcol_width, bcol_color = st.columns(3)
            key_header_bottom_type = "table_template_header_bottom_type"
            _set_widget_state(key_header_bottom_type, bottom.type)
            bottom.type = bcol_type.selectbox(
                "하단선 종류",
                border_types,
                format_func=lambda value: BORDER_TYPE_LABELS[value],
                key=key_header_bottom_type,
            )

            key_header_bottom_width = "table_template_header_bottom_width"
            _set_widget_state(key_header_bottom_width, float(bottom.width))
            bottom.width = float(
                bcol_width.number_input("하단선 두께 (pt)", min_value=0.0, max_value=5.0, step=0.1, key=key_header_bottom_width)
            )

            key_header_bottom_color = "table_template_header_bottom_color"
            _set_widget_state(key_header_bottom_color, bottom.color)
            bottom.color = bcol_color.color_picker("하단선 색", key=key_header_bottom_color)
        else:
            template.header_style.border_bottom = None

    with cell_tabs[1]:
        st.markdown("#### 본문 행 스타일")
        col_bg, col_font, col_align, col_valign = st.columns(4)
        key_body_bg_transparent = "table_template_body_bg_transparent"
        _set_widget_state(key_body_bg_transparent, template.body_style.background_color == "transparent")
        body_bg_transparent = col_bg.checkbox("배경 투명", key=key_body_bg_transparent)
        if body_bg_transparent:
            template.body_style.background_color = "transparent"
        else:
            key_body_bg = "table_template_body_bg"
            current_body_bg = template.body_style.background_color
            if current_body_bg == "transparent":
                current_body_bg = "#FFFFFF"
            _set_widget_state(key_body_bg, current_body_bg)
            template.body_style.background_color = col_bg.color_picker("배경색", key=key_body_bg)

        key_body_font = "table_template_body_font"
        _set_widget_state(key_body_font, template.body_style.font_color)
        template.body_style.font_color = col_font.color_picker("글자색", key=key_body_font)

        key_body_align = "table_template_body_align"
        _set_widget_state(key_body_align, template.body_style.align)
        template.body_style.align = col_align.selectbox(
            "정렬",
            list(H_ALIGN_LABELS.keys()),
            format_func=lambda value: H_ALIGN_LABELS[value],
            key=key_body_align,
        )

        key_body_valign = "table_template_body_valign"
        _set_widget_state(key_body_valign, template.body_style.vertical_align)
        template.body_style.vertical_align = col_valign.selectbox(
            "세로 정렬",
            list(V_ALIGN_LABELS.keys()),
            format_func=lambda value: V_ALIGN_LABELS[value],
            key=key_body_valign,
        )

        key_body_bold = "table_template_body_bold"
        _set_widget_state(key_body_bold, template.body_style.bold)
        template.body_style.bold = st.checkbox("본문 굵게", key=key_body_bold)

        st.markdown("##### 교차 행 색상 (선택)")
        key_alt_enabled = "table_template_alt_row_enabled"
        _set_widget_state(key_alt_enabled, template.alternate_row_color is not None)
        alt_enabled = st.checkbox("교차 행 색상 사용", key=key_alt_enabled)
        if alt_enabled:
            key_alt_color = "table_template_alt_row_color"
            _set_widget_state(key_alt_color, template.alternate_row_color or "#F7F9FC")
            template.alternate_row_color = st.color_picker("교차 행 색", key=key_alt_color)
        else:
            template.alternate_row_color = None

    _render_table_template_preview(template)


def _ensure_numbering_levels(config: FullConfig, target_count: int) -> None:
    levels = sorted(config.numbering.levels, key=lambda item: item.level)
    config.numbering.levels = levels

    while len(config.numbering.levels) < target_count:
        level_index = len(config.numbering.levels) + 1
        config.numbering.levels.append(
            NumberingLevel(level=level_index, format=NumberFormat.DECIMAL_DOT, start=1)
        )

    if len(config.numbering.levels) > target_count:
        config.numbering.levels = config.numbering.levels[:target_count]

    for idx, level in enumerate(config.numbering.levels, start=1):
        level.level = idx


def _numbering_level_role(idx: int, level: "NumberingLevel", mode: str) -> str:
    """레벨의 역할 문자열: 제목(H1~H6) 또는 목록(목록 1~4)."""
    if mode == "outline":
        return f"개요 {idx}"
    if idx <= 6 and not level.use_as_body:
        return f"제목 {idx} (H{idx})"
    list_depth = idx - 6 if idx > 6 else 1
    return f"본문 / 목록 {list_depth}"


def _numbering_level_summary(idx: int, level: "NumberingLevel", mode: str) -> str:
    """expander 헤더에 표시할 한줄 요약."""
    role = _numbering_level_role(idx, level, mode)
    type_tag = {"auto": "자동", "ol": "OL", "ul": "UL"}.get(level.list_type, "자동")
    indent_mm = idx * level.per_level_spaces * 3.0
    if mode == "outline":
        return f"레벨 {idx}  ·  {role}  ·  들여쓰기 {indent_mm:.0f}mm"
    preview_start = max(1, int(level.start))
    ol_ex = format_number(preview_start, level.format)
    ul_ex = level.bullet_symbol or "-"
    return f"레벨 {idx}  ·  {role}  ·  [{type_tag}]  OL: {ol_ex}  /  UL: {ul_ex}  ·  들여쓰기 {indent_mm:.0f}mm"


def _render_numbering_overview(levels: list, mode: str) -> None:
    """레벨 전체 요약 테이블을 마크다운으로 렌더링."""
    _SPACES_TO_MM = 3.0
    rows = []
    cumulative_mm = 0.0
    for idx, lv in enumerate(levels, start=1):
        cumulative_mm += lv.per_level_spaces * _SPACES_TO_MM
        role = _numbering_level_role(idx, lv, mode)
        if mode == "outline":
            fmt_str = f"개요 {idx}"
        elif mode == "preserve":
            fmt_str = "(원본 유지)"
        else:
            preview = format_number(max(1, int(lv.start)), lv.format)
            fmt_str = f"{preview} … ({NUMBERING_FORMAT_LABELS.get(lv.format, lv.format)})"
        ul_sym = lv.bullet_symbol or "-"
        indent_str = f"{cumulative_mm:.0f}mm"
        rows.append(f"| {idx} | {role} | {fmt_str} | {ul_sym} | {indent_str} |")
    header = "| 레벨 | 역할 | OL 번호형식 | UL 기호 | 누적 들여쓰기 |"
    sep    = "|------|------|-------------|---------|--------------|"
    st.markdown("\n".join([header, sep] + rows))


def _render_numbering_tab(config: FullConfig, loader: ConfigLoader) -> None:
    st.subheader("넘버링")

    # ── 프리셋 관리 ──────────────────────────────────────────────────────
    presets = loader.list_numbering_presets() or ["official", "academic"]
    numbering_selector_key = "numbering_preset_selector"
    _apply_pending_widget_state_sync(numbering_selector_key)
    _sync_sidebar_select_state(
        numbering_selector_key,
        presets,
        st.session_state.get("preset_numbering", presets[0]),
    )

    with st.expander("프리셋 관리", expanded=False):
        col_preset, col_name = st.columns([3, 2])
        preset_name = col_preset.selectbox("넘버링 프리셋", presets, key=numbering_selector_key)
        key_numbering_save_name = "numbering_save_name"
        _sync_save_name_with_selected_preset(
            tracker_key="numbering_selected_tracker",
            selected_preset=preset_name,
            save_name_key=key_numbering_save_name,
        )
        numbering_save_name = col_name.text_input("저장 이름", key=key_numbering_save_name, placeholder="numbering_name")

        col_load, col_save, col_delete, col_confirm = st.columns([1, 1, 1, 2])
        if col_load.button("불러오기", key="numbering_load_btn", use_container_width=True):
            try:
                config.numbering = loader.load_numbering_preset(preset_name)
                _queue_sidebar_selection_sync("preset_numbering", preset_name)
                _queue_widget_state_sync(numbering_selector_key, preset_name)
                st.session_state.config = config
                _clear_numbering_widget_states()
                st.success(f"'{preset_name}' 넘버링 프리셋을 적용했습니다.")
                st.rerun()
            except Exception as exc:
                st.error(f"넘버링 프리셋 로드 실패: {exc}")

        if col_save.button("저장", key="numbering_save_btn", use_container_width=True):
            raw_name = numbering_save_name.strip() or preset_name
            try:
                saved_name = loader.save_numbering_preset(raw_name, config.numbering)
                _queue_sidebar_selection_sync("preset_numbering", saved_name)
                _queue_widget_state_sync(numbering_selector_key, saved_name)
                st.success(f"'{saved_name}' 넘버링 프리셋을 저장했습니다.")
                st.rerun()
            except Exception as exc:
                st.error(f"넘버링 프리셋 저장 실패: {exc}")

        delete_confirm = col_confirm.checkbox("삭제 확인", key="numbering_delete_confirm")
        if col_delete.button("삭제", key="numbering_delete_btn", use_container_width=True):
            if not delete_confirm:
                st.warning("삭제 확인을 체크한 뒤 다시 눌러주세요.")
            else:
                try:
                    loader.delete_numbering_preset(preset_name)
                    remaining = loader.list_numbering_presets() or ["official", "academic"]
                    fallback = remaining[0]
                    _queue_sidebar_selection_sync("preset_numbering", fallback)
                    _queue_widget_state_sync(numbering_selector_key, fallback)
                    st.success(f"'{preset_name}' 넘버링 프리셋을 삭제했습니다.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"넘버링 프리셋 삭제 실패: {exc}")

    st.divider()

    # ── 넘버링 적용 방식 ─────────────────────────────────────────────────
    st.markdown("### 넘버링 적용 방식")
    MODE_DESCRIPTIONS = {
        "preserve": ("번호 유지", "마크다운 원본 번호를 그대로 유지합니다. 번호가 없으면 번호 없이 출력됩니다."),
        "auto":     ("자동 넘버링", "기존 번호를 제거하고 레벨 설정의 형식으로 새 번호를 부여합니다."),
        "outline":  ("HWP 개요 스타일", "기존 번호를 제거하고 HWP 내장 개요 스타일(개요 1~6)을 적용합니다. 번호는 HWP가 자동 부여합니다."),
    }
    mode_options = list(NUMBERING_MODE_LABEL_TO_VALUE.keys())
    current_mode_label = NUMBERING_MODE_VALUE_TO_LABEL.get(config.numbering.mode, mode_options[0])
    key_numbering_mode = "numbering_mode"
    _set_widget_state(key_numbering_mode, current_mode_label)

    mode_cols = st.columns(3)
    for col, (mode_val, (short_label, desc)) in zip(mode_cols, MODE_DESCRIPTIONS.items()):
        is_active = config.numbering.mode == mode_val
        border_color = "#E25C5C" if is_active else "#3A3A3A"
        col.markdown(
            f"<div style='border:2px solid {border_color};border-radius:8px;padding:10px 12px;min-height:90px;'>"
            f"<b>{short_label}</b><br><small style='color:#aaa'>{desc}</small></div>",
            unsafe_allow_html=True,
        )

    selected_mode_label = st.radio(
        "모드 선택",
        mode_options,
        index=mode_options.index(current_mode_label),
        key=key_numbering_mode,
        horizontal=True,
        label_visibility="collapsed",
    )
    config.numbering.mode = NUMBERING_MODE_LABEL_TO_VALUE[selected_mode_label]
    numbering_mode = config.numbering.mode

    # 행정문서 기호 — auto/preserve 모드에서만 유효
    if numbering_mode != "outline":
        key_business_symbols = "numbering_use_business_symbols"
        _set_widget_state(key_business_symbols, bool(config.numbering.use_business_symbols))
        config.numbering.use_business_symbols = st.checkbox(
            "행정문서 기호 사용 (□ ㅇ - ·)",
            key=key_business_symbols,
            help="제목에 숫자 대신 행정문서 계층 기호(□ ㅇ - ·)를 붙입니다. 목록도 ○ - · 기호로 표시됩니다.",
        )
    else:
        config.numbering.use_business_symbols = False

    st.divider()

    # ── 목차 설정 ────────────────────────────────────────────────────────
    with st.expander("목차 설정 (제목 차례)", expanded=False):
        st.caption("제목에 개요 수준(outline level)을 부여합니다. HWP에서 목차를 직접 삽입하면 이 수준이 반영됩니다. 단, 변환 시 목차 페이지가 자동 생성되지는 않습니다.")
        col_toc_en, col_toc_depth = st.columns(2)
        key_toc_enabled = "numbering_toc_enabled"
        _set_widget_state(key_toc_enabled, bool(config.toc.enabled))
        config.toc.enabled = col_toc_en.checkbox(
            "제목 차례 사용",
            key=key_toc_enabled,
            help="제목(Heading)에 개요 수준을 부여하여 HWP 목차 자동 수집 대상으로 만듭니다.",
        )
        if config.toc.enabled:
            key_toc_depth = "numbering_toc_max_depth"
            _set_widget_state(key_toc_depth, int(config.toc.max_depth))
            config.toc.max_depth = col_toc_depth.number_input(
                "최대 깊이",
                min_value=1, max_value=6, step=1,
                key=key_toc_depth,
                help="목차에 포함할 제목 최대 수준 (1=H1만, 3=H1~H3)",
            )

    st.divider()

    # ── 들여쓰기 방식 ────────────────────────────────────────────────────
    st.markdown("### 들여쓰기 방식")
    INDENT_MODE_OPTIONS = {
        "space":     ("공백 문자",    "번호/기호 앞에 공백 문자를 삽입합니다. HWP에서 폰트 크기가 바뀌면 정렬이 틀어질 수 있습니다."),
        "paragraph": ("단락 여백",   "단락 속성(leftMargin)으로 들여쓰기를 적용합니다. 폰트 크기와 무관하게 정확한 mm 기준으로 정렬됩니다."),
    }
    current_indent_mode = getattr(config.numbering, "indent_mode", "space")
    indent_mode_cols = st.columns(2)
    for col, (imode, (ilabel, idesc)) in zip(indent_mode_cols, INDENT_MODE_OPTIONS.items()):
        is_active = current_indent_mode == imode
        border_color = "#E25C5C" if is_active else "#3A3A3A"
        col.markdown(
            f"<div style='border:2px solid {border_color};border-radius:8px;padding:10px 12px;min-height:70px;'>"
            f"<b>{ilabel}</b><br><small style='color:#aaa'>{idesc}</small></div>",
            unsafe_allow_html=True,
        )
    key_indent_mode = "numbering_indent_mode"
    _set_widget_state(key_indent_mode, current_indent_mode)
    selected_indent_mode = st.radio(
        "들여쓰기 방식 선택",
        options=list(INDENT_MODE_OPTIONS.keys()),
        format_func=lambda v: INDENT_MODE_OPTIONS[v][0],
        key=key_indent_mode,
        horizontal=True,
        label_visibility="collapsed",
    )
    config.numbering.indent_mode = selected_indent_mode

    st.divider()

    # ── 레벨별 설정 ──────────────────────────────────────────────────────
    st.markdown("### 레벨별 번호 형식 및 간격")
    key_level_count = "numbering_level_count"
    _set_widget_state(key_level_count, len(config.numbering.levels))

    col_lc, col_overview_toggle = st.columns([2, 3])
    level_count = int(col_lc.number_input("사용 레벨 수", min_value=1, max_value=10, step=1, key=key_level_count))
    _ensure_numbering_levels(config, level_count)

    show_overview = col_overview_toggle.checkbox(
        "전체 레벨 요약 보기",
        value=False,
        key="numbering_show_overview",
        help="설정된 레벨 전체를 한 표로 요약합니다.",
    )
    if show_overview:
        _render_numbering_overview(config.numbering.levels, numbering_mode)

    format_options = list(NUMBERING_FORMAT_LABELS.keys())
    LIST_TYPE_LABELS = {
        "auto": "자동 (소스 따름)",
        "ol": "OL 강제",
        "ul": "UL 강제",
    }

    for idx, level in enumerate(config.numbering.levels, start=1):
        expander_label = _numbering_level_summary(idx, level, numbering_mode)
        is_body = level.use_as_body or idx > 6
        with st.expander(expander_label, expanded=(idx <= 2)):

            # ── 역할 표시 ────────────────────────────────────────────
            role_label = _numbering_level_role(idx, level, numbering_mode)
            role_color = "#5B8DD9" if not is_body else "#7DBB7D"
            st.markdown(
                f"<span style='background:{role_color};color:#fff;border-radius:4px;"
                f"padding:2px 8px;font-size:0.82em;font-weight:600'>{role_label}</span>",
                unsafe_allow_html=True,
            )
            st.markdown("")

            # ── 본문 전환 ────────────────────────────────────────────
            key_use_as_body = f"numbering_level_{idx}_use_as_body"
            _set_widget_state(key_use_as_body, bool(level.use_as_body))
            level.use_as_body = st.checkbox(
                "본문 단계로 사용",
                key=key_use_as_body,
                help="이 레벨(및 하위)을 제목이 아닌 본문 위계로 처리합니다.",
            )

            if numbering_mode == "outline":
                # outline 모드: 번호는 HWP가 결정 — 형식 설정 불필요, 들여쓰기만 편집
                st.caption("HWP 개요 스타일 모드: 번호 형식은 HWP 내부 스타일이 결정합니다.")
            else:
                # ── OL / UL 설정 탭 ──────────────────────────────
                inner_tabs = st.tabs(["순서 목록 (OL)", "비순서 목록 (UL)", "목록 유형 강제"])

                with inner_tabs[0]:
                    st.caption("`1.` `가.` `(1)` 등 번호가 있는 목록, 또는 제목(heading)에 적용됩니다.")
                    col_format, col_start, col_preview = st.columns([3, 1, 2])
                    key_format = f"numbering_level_{idx}_format"
                    if st.session_state.get(key_format) not in format_options:
                        st.session_state[key_format] = level.format
                    _set_widget_state(key_format, level.format)
                    level.format = col_format.selectbox(
                        "번호 형식",
                        format_options,
                        format_func=lambda value: NUMBERING_FORMAT_LABELS[value],
                        key=key_format,
                    )
                    key_start = f"numbering_level_{idx}_start"
                    _set_widget_state(key_start, int(level.start))
                    level.start = int(
                        col_start.number_input("시작 번호", min_value=0, max_value=999, step=1, key=key_start)
                    )
                    preview_start = max(1, int(level.start))
                    examples = "  →  ".join(
                        format_number(preview_start + d, level.format) for d in range(4)
                    )
                    col_preview.markdown(f"**미리보기**\n\n`{examples}`")

                with inner_tabs[1]:
                    st.caption("`- item` `* item` 등 기호 목록일 때 사용할 기호를 지정합니다.")
                    QUICK_BULLETS = ["-", "·", "•", "○", "ㅇ", "□", "▷", "→", "※"]
                    key_bullet = f"numbering_level_{idx}_bullet_symbol"
                    _set_widget_state(key_bullet, str(level.bullet_symbol) or "-")
                    current_bullet = st.session_state.get(key_bullet, level.bullet_symbol or "-")

                    col_quick, col_custom = st.columns([3, 2])
                    quick_selected = col_quick.radio(
                        "빠른 선택",
                        QUICK_BULLETS,
                        index=QUICK_BULLETS.index(current_bullet) if current_bullet in QUICK_BULLETS else 0,
                        horizontal=True,
                        key=f"numbering_level_{idx}_bullet_quick",
                    )
                    custom_val = col_custom.text_input(
                        "직접 입력 (우선 적용)",
                        key=key_bullet,
                        max_chars=4,
                        help="빠른 선택 기호 외의 기호를 직접 입력합니다. 입력 시 빠른 선택보다 우선합니다.",
                    )
                    level.bullet_symbol = (custom_val.strip() or quick_selected) or "-"
                    st.caption(f"미리보기:  **{level.bullet_symbol}** 항목 텍스트")

                with inner_tabs[2]:
                    st.caption("마크다운 소스 형태와 무관하게 이 레벨을 OL 또는 UL로 고정합니다.")
                    list_type_options = list(LIST_TYPE_LABELS.keys())
                    key_list_type = f"numbering_level_{idx}_list_type"
                    _set_widget_state(key_list_type, level.list_type)
                    selected_list_type = st.radio(
                        "목록 유형 강제",
                        options=list_type_options,
                        format_func=lambda v: LIST_TYPE_LABELS[v],
                        key=key_list_type,
                        horizontal=True,
                        help="자동: md 파일 형태 그대로 / 강제: OL·UL 고정",
                    )
                    level.list_type = selected_list_type
                    if selected_list_type != "auto":
                        forced_label = "순서 목록(OL)" if selected_list_type == "ol" else "비순서 목록(UL)"
                        st.info(f"이 레벨은 마크다운 소스와 무관하게 {forced_label}로 처리됩니다.")

            # ── 간격 및 들여쓰기 ─────────────────────────────────────
            st.markdown("**들여쓰기 · 간격**")
            _SPACES_TO_MM = 3.0
            col_spaces, col_gap, col_sb, col_sa = st.columns(4)

            key_spaces = f"numbering_level_{idx}_per_level_spaces"
            _set_widget_state(key_spaces, int(level.per_level_spaces))
            level.per_level_spaces = int(
                col_spaces.number_input("들여쓰기 (칸)", min_value=0, max_value=8, step=1, key=key_spaces,
                                        help="1칸 = 3mm. 레벨 1부터 누적 적용됩니다.")
            )
            # 누적 들여쓰기 mm 환산 표시
            cumul_mm = sum(
                lv.per_level_spaces * _SPACES_TO_MM
                for lv in config.numbering.levels[:idx]
            )
            col_spaces.caption(f"누적 {cumul_mm:.0f}mm")

            key_gap = f"numbering_level_{idx}_content_gap_mm"
            _set_widget_state(key_gap, float(level.content_gap_mm))
            level.content_gap_mm = float(
                col_gap.number_input("번호↔본문 간격 (mm)", min_value=0.0, max_value=10.0, step=0.5, key=key_gap,
                                     help="번호/기호와 본문 텍스트 사이의 간격입니다.")
            )

            key_space_before = f"numbering_level_{idx}_space_before"
            _set_widget_state(key_space_before, float(level.space_before_mm))
            level.space_before_mm = col_sb.number_input(
                "단락 앞 (mm)", min_value=0.0, max_value=50.0, step=0.5, key=key_space_before,
                help="이 레벨 단락 위의 여백입니다."
            )

            key_space_after = f"numbering_level_{idx}_space_after"
            _set_widget_state(key_space_after, float(level.space_after_mm))
            level.space_after_mm = col_sa.number_input(
                "단락 뒤 (mm)", min_value=0.0, max_value=50.0, step=0.5, key=key_space_after,
                help="이 레벨 단락 아래의 여백입니다."
            )

            key_hanging = f"numbering_level_{idx}_apply_hanging"
            _set_widget_state(key_hanging, bool(level.apply_hanging_indent))
            level.apply_hanging_indent = st.checkbox(
                "내어쓰기 적용 (번호/기호 폭 기준)",
                key=key_hanging,
                help="번호/기호 너비만큼 본문 두 번째 줄 이후를 안으로 들여씁니다.",
            )
            if level.apply_hanging_indent:
                key_step = f"numbering_level_{idx}_per_level_mm"
                _set_widget_state(key_step, float(level.per_level_mm))
                level.per_level_mm = float(
                    st.number_input(
                        "내어쓰기 보정 (mm)",
                        min_value=0.0, max_value=30.0, step=0.5,
                        key=key_step,
                        help="번호 폭 자동 계산 외에 추가로 보정할 mm입니다.",
                    )
                )

    st.session_state.config = config


def _render_style_tab(config: FullConfig, loader: ConfigLoader) -> None:
    st.subheader("문장 스타일")
    st.caption(
        "위계(제목1~제목6/본문)별로 글자속성과 문단속성을 직접 설정할 수 있습니다. "
        "설정값은 변환 시 HWPX에 그대로 반영됩니다."
    )

    st.markdown("### 문장 스타일 프리셋 관리")
    style_presets = loader.list_style_presets() or ["formal", "modern", "academic"]
    style_selector_key = "style_detail_preset_selector"
    _apply_pending_widget_state_sync(style_selector_key)
    _sync_sidebar_select_state(
        style_selector_key,
        style_presets,
        st.session_state.get("preset_style", style_presets[0]),
    )

    col_select, col_name = st.columns([2, 2])
    selected_style_preset = col_select.selectbox("프리셋 선택", style_presets, key=style_selector_key)
    key_style_save_name = "style_detail_save_name"
    _sync_save_name_with_selected_preset(
        tracker_key="style_detail_selected_tracker",
        selected_preset=selected_style_preset,
        save_name_key=key_style_save_name,
    )
    style_save_name = col_name.text_input("저장 이름", key=key_style_save_name, placeholder="스타일_프리셋_이름")

    active_style_preset = st.session_state.get(ACTIVE_STYLE_PRESET_KEY)
    if active_style_preset != selected_style_preset:
        try:
            _apply_style_preset(config, loader, selected_style_preset)
            _queue_sidebar_selection_sync("preset_style", selected_style_preset)
            _queue_widget_state_sync(style_selector_key, selected_style_preset)
            _clear_style_widget_states()
            st.rerun()
        except Exception as exc:
            st.error(f"문장 스타일 프리셋 동기화 실패: {exc}")
            return

    col_load, col_save, col_delete, col_confirm = st.columns([1, 1, 1, 2])
    if col_load.button("불러오기", key="style_detail_load_btn", use_container_width=True):
        try:
            _apply_style_preset(config, loader, selected_style_preset)
            _queue_sidebar_selection_sync("preset_style", selected_style_preset)
            _queue_widget_state_sync(style_selector_key, selected_style_preset)
            _clear_style_widget_states()
            st.success(f"'{selected_style_preset}' 문장 스타일 프리셋을 불러왔습니다.")
            st.rerun()
        except Exception as exc:
            st.error(f"문장 스타일 프리셋 로드 실패: {exc}")

    if col_save.button("저장", key="style_detail_save_btn", use_container_width=True):
        raw_name = style_save_name.strip() or selected_style_preset
        try:
            saved_name = loader.save_style_preset(raw_name, config.style)
            st.session_state[ACTIVE_STYLE_PRESET_KEY] = saved_name
            _queue_sidebar_selection_sync("preset_style", saved_name)
            _queue_widget_state_sync(style_selector_key, saved_name)
            _persist_preset_state(loader)
            st.success(f"'{saved_name}' 문장 스타일 프리셋을 저장했습니다.")
            st.rerun()
        except Exception as exc:
            st.error(f"문장 스타일 프리셋 저장 실패: {exc}")

    delete_confirm = col_confirm.checkbox("삭제 확인", key="style_detail_delete_confirm")
    if col_delete.button("삭제", key="style_detail_delete_btn", use_container_width=True):
        if not delete_confirm:
            st.warning("삭제 확인을 체크한 뒤 다시 눌러주세요.")
        else:
            try:
                loader.delete_style_preset(selected_style_preset)
                remaining = [name for name in loader.list_style_presets() if name != selected_style_preset]
                fallback = remaining[0] if remaining else "formal"
                _apply_style_preset(config, loader, fallback)
                _queue_sidebar_selection_sync("preset_style", fallback)
                _queue_widget_state_sync(style_selector_key, fallback)
                _clear_style_widget_states()
                st.success(f"'{selected_style_preset}' 문장 스타일 프리셋을 삭제했습니다.")
                st.rerun()
            except Exception as exc:
                st.error(f"문장 스타일 프리셋 삭제 실패: {exc}")

    top_tabs = st.tabs(["위계 스타일", "기타 요소"])

    with top_tabs[0]:
        st.caption("💡 제목 위계의 단락 간격(앞/뒤)은 넘버링 탭의 레벨별 설정에서 관리됩니다.")
        hierarchy_tabs = st.tabs([label for _, label in HIERARCHY_STYLE_FIELDS])
        for tab, (field_name, label) in zip(hierarchy_tabs, HIERARCHY_STYLE_FIELDS):
            with tab:
                style = getattr(config.style, field_name)
                _render_char_style_editor(style, f"hierarchy_{field_name}", label, show_spacing=False, show_indent=False)

    with top_tabs[1]:
        other_tabs = st.tabs([label for _, label in OTHER_STYLE_FIELDS])
        for tab, (field_name, label) in zip(other_tabs, OTHER_STYLE_FIELDS):
            with tab:
                style = getattr(config.style, field_name)
                show_sp = field_name != "code_inline"
                _render_char_style_editor(style, f"other_{field_name}", label, show_spacing=show_sp, show_indent=show_sp)

    st.session_state.config = config


def _render_table_style_tab(config: FullConfig, loader: ConfigLoader) -> None:
    st.subheader("표 스타일")
    st.caption("표 템플릿(테두리·배경·정렬·동작)과 표 내 글자 스타일을 설정합니다.")

    table_tabs = st.tabs(["표 템플릿", "표 글자 스타일"])
    with table_tabs[0]:
        _render_table_template_editor(config, loader)
    with table_tabs[1]:
        text_tabs = st.tabs([label for _, label in TABLE_STYLE_FIELDS])
        for tab, (field_name, label) in zip(text_tabs, TABLE_STYLE_FIELDS):
            with tab:
                style = getattr(config.style, field_name)
                _render_char_style_editor(style, f"table_text_{field_name}", label, show_indent=False)

    st.session_state.config = config


def _render_convert_tab(config: FullConfig) -> None:
    st.subheader("변환")
    mode_label = st.radio("변환 방식", list(CONVERT_MODE_LABEL_TO_VALUE.keys()), horizontal=True)
    mode = CONVERT_MODE_LABEL_TO_VALUE[mode_label]

    if mode == "single":
        uploaded = st.file_uploader("마크다운 파일 업로드", type=["md", "txt"])
        if uploaded:
            md_text = uploaded.read().decode("utf-8", errors="replace")
            with st.expander("마크다운 미리보기", expanded=False):
                st.code(md_text[:4000], language="markdown")

            if st.button("변환 실행", type="primary", use_container_width=True):
                try:
                    with st.spinner("변환 중..."):
                        out_name, out_bytes = _single_convert_bytes(md_text, uploaded.name, config)
                    st.download_button(
                        "HWPX 다운로드",
                        data=out_bytes,
                        file_name=out_name,
                        mime="application/hwp+zip",
                        use_container_width=True,
                    )
                    st.success(f"변환 완료: {out_name}")
                except Exception as exc:
                    st.error(f"변환 실패: {exc}")

    elif mode == "batch":
        input_dir = st.text_input("입력 폴더", placeholder=r"C:\docs\reports")
        output_dir_text = st.text_input("출력 폴더 (선택)", placeholder=r"C:\docs\reports\hwpx_output")

        if st.button("일괄 변환 실행", type="primary", use_container_width=True):
            if not input_dir:
                st.error("입력 폴더를 입력하세요.")
                return

            in_path = Path(input_dir)
            out_path = Path(output_dir_text) if output_dir_text else in_path / "hwpx_output"
            if not in_path.exists() or not in_path.is_dir():
                st.error("입력 폴더 경로가 올바르지 않습니다.")
                return

            with st.spinner("일괄 변환 실행 중..."):
                results = convert_batch(in_path, out_path, config)
            st.success(f"완료: {len(results)}개 파일 -> {out_path}")

    else:  # Merge
        input_dir = st.text_input("입력 폴더", placeholder=r"C:\docs\chapters", key="merge_input")
        output_name = st.text_input("출력 파일명", value="병합_보고서.hwpx")
        sort_label = st.selectbox("정렬 기준", list(SORT_KEY_LABEL_TO_VALUE.keys()))
        sort_key = SORT_KEY_LABEL_TO_VALUE[sort_label]

        if st.button("병합 변환 실행", type="primary", use_container_width=True):
            if not input_dir:
                st.error("입력 폴더를 입력하세요.")
                return

            in_path = Path(input_dir)
            if not in_path.exists() or not in_path.is_dir():
                st.error("입력 폴더 경로가 올바르지 않습니다.")
                return

            out_path = in_path / output_name
            with st.spinner("병합 변환 실행 중..."):
                result = convert_merge(in_path, out_path, config, sort_key=sort_key)
            st.success(f"병합 완료: {result}")


def _render_metadata_tab(config: FullConfig) -> None:
    st.subheader("메타데이터")
    st.caption("이 정보는 설정 JSON에 저장됩니다. 현재 변환 엔진에서 HWPX 문서 속성으로 직접 기록되지는 않습니다.")
    config.metadata.title = st.text_input("제목", value=config.metadata.title)
    config.metadata.author = st.text_input("작성자", value=config.metadata.author)
    config.metadata.department = st.text_input("부서", value=config.metadata.department)

    auto_date = st.checkbox("오늘 날짜 자동 사용", value=(config.metadata.date == "auto"))
    if auto_date:
        config.metadata.date = "auto"
        st.caption(f"날짜: {date.today():%Y. %m. %d.}")
    else:
        config.metadata.date = st.text_input("날짜", value=config.metadata.date or "")

    config.metadata.classification = st.selectbox(
        "보안 등급",
        ["일반", "대외비", "비밀", "극비"],
        index=["일반", "대외비", "비밀", "극비"].index(config.metadata.classification),
    )

    st.session_state.config = config


def _render_document_layout_tab(config: FullConfig, loader: ConfigLoader) -> None:
    st.subheader("문서 속성")
    st.caption("문서 여백, 머릿말/꼬릿말 등 문서 레이아웃 속성을 설정합니다.")

    st.markdown("### 문서 속성 프리셋 관리")
    layout_presets = loader.list_layout_presets() or ["a4_official"]
    layout_selector_key = "doc_layout_preset_selector"
    _apply_pending_widget_state_sync(layout_selector_key)
    _sync_sidebar_select_state(
        layout_selector_key,
        layout_presets,
        st.session_state.get("preset_layout", layout_presets[0]),
    )

    col_select, col_name = st.columns([3, 2])
    selected_layout = col_select.selectbox("문서 속성 프리셋", layout_presets, key=layout_selector_key)
    key_layout_save_name = "doc_layout_save_name"
    _sync_save_name_with_selected_preset(
        tracker_key="layout_selected_tracker",
        selected_preset=selected_layout,
        save_name_key=key_layout_save_name,
    )
    layout_save_name = col_name.text_input("저장 이름", key=key_layout_save_name, placeholder="문서속성_프리셋_이름")

    col_load, col_save, col_delete, col_confirm = st.columns([1, 1, 1, 2])
    if col_load.button("불러오기", key="doc_layout_load_btn", use_container_width=True):
        try:
            config.document_layout = loader.load_layout_preset(selected_layout)
            _queue_sidebar_selection_sync("preset_layout", selected_layout)
            _queue_widget_state_sync(layout_selector_key, selected_layout)
            st.session_state.config = config
            _clear_layout_widget_states()
            st.success(f"'{selected_layout}' 문서 속성 프리셋을 적용했습니다.")
            st.rerun()
        except Exception as exc:
            st.error(f"문서 속성 프리셋 로드 실패: {exc}")

    if col_save.button("저장", key="doc_layout_save_btn", use_container_width=True):
        raw_name = layout_save_name.strip() or selected_layout
        try:
            saved_name = loader.save_layout_preset(raw_name, config.document_layout)
            _queue_sidebar_selection_sync("preset_layout", saved_name)
            _queue_widget_state_sync(layout_selector_key, saved_name)
            st.success(f"'{saved_name}' 문서 속성 프리셋을 저장했습니다.")
            st.rerun()
        except Exception as exc:
            st.error(f"문서 속성 프리셋 저장 실패: {exc}")

    delete_confirm = col_confirm.checkbox("삭제 확인", key="doc_layout_delete_confirm")
    if col_delete.button("삭제", key="doc_layout_delete_btn", use_container_width=True):
        if not delete_confirm:
            st.warning("삭제 확인을 체크한 뒤 다시 눌러주세요.")
        else:
            try:
                loader.delete_layout_preset(selected_layout)
                remaining = loader.list_layout_presets() or ["a4_official"]
                fallback = remaining[0]
                _queue_sidebar_selection_sync("preset_layout", fallback)
                _queue_widget_state_sync(layout_selector_key, fallback)
                st.success(f"'{selected_layout}' 문서 속성 프리셋을 삭제했습니다.")
                st.rerun()
            except Exception as exc:
                st.error(f"문서 속성 프리셋 삭제 실패: {exc}")

    paper = config.document_layout.paper_size
    st.markdown("### 용지 설정")
    col_paper_type, col_orientation, col_paper_info = st.columns([2, 2, 3])

    paper_types = list(PAPER_SIZE_MM.keys())
    if paper.type not in paper_types:
        paper.type = "A4"
        paper.width_mm, paper.height_mm = PAPER_SIZE_MM["A4"]

    key_paper_type = "doc_layout_paper_type"
    _set_widget_state(key_paper_type, paper.type)
    selected_paper_type = col_paper_type.selectbox(
        "용지 크기",
        paper_types,
        format_func=lambda value: PAPER_SIZE_LABELS.get(value, value),
        key=key_paper_type,
    )
    if paper.type != selected_paper_type:
        paper.type = selected_paper_type
        width_mm, height_mm = PAPER_SIZE_MM[selected_paper_type]
        paper.width_mm = width_mm
        paper.height_mm = height_mm

    current_orientation_label = ORIENTATION_VALUE_TO_LABEL.get(paper.orientation, "세로")
    key_orientation = "doc_layout_orientation"
    _set_widget_state(key_orientation, current_orientation_label)
    selected_orientation_label = col_orientation.selectbox(
        "문서 방향",
        list(ORIENTATION_LABEL_TO_VALUE.keys()),
        key=key_orientation,
    )
    paper.orientation = ORIENTATION_LABEL_TO_VALUE[selected_orientation_label]

    preview_width = paper.height_mm if paper.orientation == "landscape" else paper.width_mm
    preview_height = paper.width_mm if paper.orientation == "landscape" else paper.height_mm
    col_paper_info.caption(f"현재 페이지 크기: {preview_width:.1f} x {preview_height:.1f} mm")

    margins = config.document_layout.margins
    st.markdown("### 여백 (mm)")
    col_top, col_bottom, col_left, col_right = st.columns(4)

    key_top = "doc_layout_margin_top"
    _set_widget_state(key_top, float(margins.top))
    margins.top = float(col_top.number_input("상단", min_value=0.0, max_value=100.0, step=0.5, key=key_top))

    key_bottom = "doc_layout_margin_bottom"
    _set_widget_state(key_bottom, float(margins.bottom))
    margins.bottom = float(col_bottom.number_input("하단", min_value=0.0, max_value=100.0, step=0.5, key=key_bottom))

    key_left = "doc_layout_margin_left"
    _set_widget_state(key_left, float(margins.left))
    margins.left = float(col_left.number_input("좌측", min_value=0.0, max_value=100.0, step=0.5, key=key_left))

    key_right = "doc_layout_margin_right"
    _set_widget_state(key_right, float(margins.right))
    margins.right = float(col_right.number_input("우측", min_value=0.0, max_value=100.0, step=0.5, key=key_right))

    col_header_margin, col_footer_margin, _ = st.columns(3)
    key_header_margin = "doc_layout_margin_header"
    _set_widget_state(key_header_margin, float(margins.header))
    margins.header = float(
        col_header_margin.number_input("머릿말 여백", min_value=0.0, max_value=50.0, step=0.5, key=key_header_margin)
    )

    key_footer_margin = "doc_layout_margin_footer"
    _set_widget_state(key_footer_margin, float(margins.footer))
    margins.footer = float(
        col_footer_margin.number_input("꼬릿말 여백", min_value=0.0, max_value=50.0, step=0.5, key=key_footer_margin)
    )

    st.markdown("### 머릿말 / 꼬릿말")
    header = config.document_layout.header
    footer = config.document_layout.footer

    hcol_enabled, hcol_text = st.columns([1, 3])
    key_header_enabled = "doc_layout_header_enabled"
    _set_widget_state(key_header_enabled, bool(header.enabled))
    header.enabled = hcol_enabled.checkbox("머릿말 사용", key=key_header_enabled)

    key_header_text = "doc_layout_header_text"
    _set_widget_state(key_header_text, header.text)
    header.text = hcol_text.text_input("머릿말 텍스트", key=key_header_text, disabled=not header.enabled)

    fcol_enabled, fcol_text = st.columns([1, 3])
    key_footer_enabled = "doc_layout_footer_enabled"
    _set_widget_state(key_footer_enabled, bool(footer.enabled))
    footer.enabled = fcol_enabled.checkbox("꼬릿말 사용", key=key_footer_enabled)

    key_footer_text = "doc_layout_footer_text"
    _set_widget_state(key_footer_text, footer.text)
    footer.text = fcol_text.text_input("꼬릿말 텍스트", key=key_footer_text, disabled=not footer.enabled)

    st.session_state.config = config


def _render_raw_config_editor(config: FullConfig, loader: ConfigLoader) -> None:
    st.subheader("원본 설정 JSON")

    st.markdown("### JSON 파일")
    col_upload, col_download = st.columns(2)
    with col_upload:
        uploaded_config = st.file_uploader(
            "설정 JSON 불러오기",
            type=["json"],
            key="raw_config_uploader",
        )
        if uploaded_config is not None and _load_config_from_upload(uploaded_config, loader):
            st.rerun()

    with col_download:
        st.download_button(
            "현재 설정 JSON 다운로드",
            data=st.session_state.config.model_dump_json(indent=2),
            file_name="md2hwp_config.json",
            mime="application/json",
            use_container_width=True,
            key="raw_config_download_btn",
        )

    st.markdown("### JSON 직접 편집")
    if "raw_config_text" not in st.session_state:
        st.session_state.raw_config_text = config.model_dump_json(indent=2)

    raw_text = st.text_area(
        "JSON 직접 편집",
        value=st.session_state.raw_config_text,
        height=320,
    )

    col_apply, col_reset = st.columns(2)
    with col_apply:
        if st.button("JSON 적용", use_container_width=True):
            try:
                data = json.loads(raw_text)
                st.session_state.config = FullConfig(**data)
                st.session_state.config.report_template = None
                _clear_all_widget_states()
                _clear_active_style_preset(loader)
                st.session_state.raw_config_text = st.session_state.config.model_dump_json(indent=2)
                st.success("설정 JSON을 적용했습니다.")
            except Exception as exc:
                st.error(f"JSON 형식 오류: {exc}")

    with col_reset:
        if st.button("현재 설정으로 편집기 초기화", use_container_width=True):
            st.session_state.raw_config_text = st.session_state.config.model_dump_json(indent=2)
            st.info("편집기를 초기화했습니다.")


def main() -> None:
    st.set_page_config(page_title="md2hwp 변환기", page_icon="📝", layout="wide")

    loader = ConfigLoader()
    _restore_preset_state(loader)
    config = _init_config(loader)

    with st.sidebar:
        st.markdown("## md2hwp")
        st.caption("마크다운을 HWPX로 변환")

        _apply_presets(loader)

    tabs = st.tabs(["변환", "문장 스타일", "넘버링", "표 스타일", "문서 속성", "메타데이터", "원본 JSON"])
    with tabs[0]:
        _render_convert_tab(st.session_state.config)
    with tabs[1]:
        _render_style_tab(st.session_state.config, loader)
    with tabs[2]:
        _render_numbering_tab(st.session_state.config, loader)
    with tabs[3]:
        _render_table_style_tab(st.session_state.config, loader)
    with tabs[4]:
        _render_document_layout_tab(st.session_state.config, loader)
    with tabs[5]:
        _render_metadata_tab(st.session_state.config)
    with tabs[6]:
        _render_raw_config_editor(st.session_state.config, loader)


if __name__ == "__main__":
    main()
