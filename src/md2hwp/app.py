"""md2hwp Streamlit 웹 UI 메인 앱.

모든 설정을 시각적 UI로 제공하며, JSON을 직접 편집하지 않습니다.
"""

from __future__ import annotations

import io
import tempfile
from pathlib import Path
from datetime import date

import streamlit as st

from md2hwp.config.loader import ConfigLoader
from md2hwp.config.models import (
    FullConfig, StyleConfig, CharStyle, NumberingConfig, NumberingLevel,
    NumberFormat, DocumentLayoutConfig, Margins, PaperSize,
    HeaderFooterConfig, MetadataConfig, ConversionMode,
)
from md2hwp.converter.engine import convert_md_to_hwpx
from md2hwp.converter.batch import convert_single, convert_batch, convert_merge

# ── 페이지 설정 ──────────────────────────────

st.set_page_config(
    page_title="md2hwp - AI 보고서 변환기",
    page_icon="📄",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── CSS ──────────────────────────────────────

st.markdown("""
<style>
    .main-header { font-size: 1.8rem; font-weight: 700; margin-bottom: 0.5rem; }
    .sub-header { font-size: 0.95rem; color: #888; margin-bottom: 1.5rem; }
    .stTabs [data-baseweb="tab-list"] { gap: 8px; }
    .stTabs [data-baseweb="tab"] {
        padding: 8px 20px; border-radius: 8px 8px 0 0;
        font-weight: 600;
    }
    div[data-testid="stSidebar"] { background: #fafbfc; }
</style>
""", unsafe_allow_html=True)


def main() -> None:
    loader = ConfigLoader()

    # ── 사이드바 ──────────────────────────
    with st.sidebar:
        st.markdown("## 📄 md2hwp")
        st.caption("AI 생성 마크다운 → 보고용 HWPX")
        st.divider()

        # 설정 저장/불러오기
        st.markdown("### ⚙️ 설정 관리")
        col_save, col_load = st.columns(2)
        with col_save:
            if st.button("💾 저장", use_container_width=True):
                _save_config(loader)
        with col_load:
            uploaded_config = st.file_uploader(
                "불러오기", type=["json"], label_visibility="collapsed"
            )
            if uploaded_config:
                _load_config(uploaded_config, loader)

        st.divider()

        # 보고서 템플릿 선택
        st.markdown("### 📋 보고서 템플릿")
        templates = loader.list_report_templates()
        template_names = ["(선택 안 함)"] + templates
        selected_template = st.selectbox(
            "템플릿", template_names, label_visibility="collapsed"
        )

        # 스타일 프리셋 선택
        st.markdown("### 🎨 스타일 프리셋")
        style_presets = loader.list_style_presets() or ["formal", "modern", "academic"]
        selected_style = st.selectbox(
            "스타일", style_presets, label_visibility="collapsed"
        )

        # 번호부여 프리셋
        st.markdown("### 🔢 번호부여 프리셋")
        num_presets = loader.list_numbering_presets() or ["official", "academic"]
        selected_numbering = st.selectbox(
            "번호부여", num_presets, label_visibility="collapsed"
        )

    # ── 메인 영역 탭 ──────────────────────────

    tab_convert, tab_style, tab_numbering, tab_table, tab_layout, tab_meta = st.tabs([
        "🔄 변환", "🎨 스타일", "🔢 번호", "📊 표", "📐 문서규격", "ℹ️ 메타데이터"
    ])

    # 세션 상태 초기화
    if "config" not in st.session_state:
        st.session_state.config = loader.build_config(
            style_preset=selected_style,
            numbering_preset=selected_numbering,
            report_template=selected_template if selected_template != "(선택 안 함)" else None,
        )

    config: FullConfig = st.session_state.config

    # ── 변환 탭 ──────────────────────────
    with tab_convert:
        _render_convert_tab(config, loader)

    # ── 스타일 탭 ──────────────────────────
    with tab_style:
        _render_style_tab(config)

    # ── 번호 탭 ──────────────────────────
    with tab_numbering:
        _render_numbering_tab(config)

    # ── 표 탭 ──────────────────────────
    with tab_table:
        _render_table_tab(config, loader)

    # ── 문서규격 탭 ──────────────────────────
    with tab_layout:
        _render_layout_tab(config)

    # ── 메타데이터 탭 ──────────────────────────
    with tab_meta:
        _render_metadata_tab(config)


# ══════════════════════════════════════════════
# 변환 탭
# ══════════════════════════════════════════════

def _render_convert_tab(config: FullConfig, loader: ConfigLoader) -> None:
    st.markdown("### 변환 모드")

    mode = st.radio(
        "모드 선택",
        ["단일 변환", "일괄 변환", "병합 변환"],
        horizontal=True,
        label_visibility="collapsed",
    )

    if mode == "단일 변환":
        st.info("📄 1개 MD 파일 → 1개 HWPX 파일")
        uploaded = st.file_uploader("마크다운 파일 업로드", type=["md", "txt"])

        if uploaded:
            md_text = uploaded.read().decode("utf-8")
            with st.expander("📝 원본 미리보기", expanded=False):
                st.code(md_text[:2000], language="markdown")

            if st.button("🔄 변환 실행", type="primary", use_container_width=True):
                with st.spinner("변환 중..."):
                    result_path = _do_single_convert(md_text, uploaded.name, config)
                    if result_path and result_path.exists():
                        with open(result_path, "rb") as f:
                            st.download_button(
                                "⬇️ HWPX 다운로드",
                                data=f.read(),
                                file_name=result_path.name,
                                mime="application/hwp+zip",
                                use_container_width=True,
                            )
                        st.success(f"✅ 변환 완료: {result_path.name}")

    elif mode == "일괄 변환":
        st.info("📁 폴더 내 모든 MD → 각각 HWPX")
        folder_path = st.text_input("폴더 경로 입력", placeholder="C:\\Documents\\reports")
        if folder_path and st.button("🔄 일괄 변환 실행", type="primary"):
            folder = Path(folder_path)
            if folder.exists() and folder.is_dir():
                with st.spinner("일괄 변환 중..."):
                    output_dir = folder / "hwpx_output"
                    results = convert_batch(folder, output_dir, config)
                    st.success(f"✅ {len(results)}개 파일 변환 완료 → {output_dir}")
            else:
                st.error("유효한 폴더 경로를 입력하세요.")

    elif mode == "병합 변환":
        st.info("📁 폴더 내 모든 MD → 1개 통합 HWPX")
        folder_path = st.text_input("폴더 경로 입력", placeholder="C:\\Documents\\chapters")
        sort_option = st.selectbox("정렬 기준", ["파일명 순", "수정일 순"])
        output_name = st.text_input("출력 파일 이름", value="merged_report.hwpx")

        if folder_path and st.button("🔄 병합 변환 실행", type="primary"):
            folder = Path(folder_path)
            if folder.exists() and folder.is_dir():
                sort_key = "name" if sort_option == "파일명 순" else "modified"
                with st.spinner("병합 변환 중..."):
                    result = convert_merge(
                        folder, folder / output_name, config, sort_key=sort_key
                    )
                    st.success(f"✅ 병합 완료: {result}")
            else:
                st.error("유효한 폴더 경로를 입력하세요.")


def _do_single_convert(md_text: str, filename: str, config: FullConfig) -> Path | None:
    """단일 변환 실행."""
    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            out_name = Path(filename).stem + ".hwpx"
            out_path = Path(tmpdir) / out_name
            result = convert_md_to_hwpx(md_text, config, out_path)
            # temp에서 복사
            final_path = Path(tempfile.gettempdir()) / out_name
            import shutil
            shutil.copy2(str(result), str(final_path))
            return final_path
    except Exception as e:
        st.error(f"변환 실패: {e}")
        return None


# ══════════════════════════════════════════════
# 스타일 탭
# ══════════════════════════════════════════════

def _render_style_tab(config: FullConfig) -> None:
    st.markdown("### 요소별 스타일 편집")
    st.caption("각 마크다운 요소의 폰트, 크기, 자간, 장평 등을 조정합니다.")

    ELEMENTS = {
        "제목 1 (H1)": "heading1", "제목 2 (H2)": "heading2",
        "제목 3 (H3)": "heading3", "제목 4 (H4)": "heading4",
        "본문": "body", "인라인 코드": "code_inline",
        "코드 블록": "code_block", "인용문": "blockquote",
        "표 헤더": "table_header", "표 본문": "table_body",
    }

    FONTS = [
        "맑은 고딕", "휴먼명조", "HY견고딕", "HY중고딕",
        "한컴돋움", "바탕", "돋움", "굴림",
        "나눔고딕", "나눔명조", "나눔스퀘어", "D2Coding",
    ]

    selected_element = st.selectbox("편집할 요소", list(ELEMENTS.keys()))
    attr_name = ELEMENTS[selected_element]
    style: CharStyle = getattr(config.style, attr_name)

    col1, col2 = st.columns(2)

    with col1:
        st.markdown("#### 글자 설정")
        font_idx = FONTS.index(style.font_name) if style.font_name in FONTS else 0
        new_font = st.selectbox("폰트", FONTS, index=font_idx)
        new_size = st.slider("크기 (pt)", 6.0, 36.0, style.font_size, 0.5)
        new_bold = st.checkbox("굵게", style.bold)
        new_italic = st.checkbox("기울임", style.italic)
        new_color = st.color_picker("글자 색상", style.color)

    with col2:
        st.markdown("#### 간격 설정")
        new_letter = st.slider("자간 (%)", -50, 50, style.letter_spacing)
        new_charw = st.slider("장평 (%)", 50, 200, style.char_width)
        new_line = st.slider("줄간격 (%)", 100, 300, style.line_spacing)
        new_sbefore = st.slider("문단 위 간격 (pt)", 0.0, 40.0, style.space_before, 0.5)
        new_safter = st.slider("문단 아래 간격 (pt)", 0.0, 40.0, style.space_after, 0.5)

    if st.button("✅ 스타일 적용", use_container_width=True):
        updated = CharStyle(
            font_name=new_font, font_size=new_size,
            bold=new_bold, italic=new_italic, color=new_color,
            letter_spacing=new_letter, char_width=new_charw,
            line_spacing=new_line,
            space_before=new_sbefore, space_after=new_safter,
        )
        setattr(config.style, attr_name, updated)
        st.session_state.config = config
        st.success(f"'{selected_element}' 스타일 적용 완료")

    # 미리보기
    with st.expander("👁️ 현재 스타일 요약", expanded=True):
        preview_data = {}
        for name, attr in ELEMENTS.items():
            s = getattr(config.style, attr)
            preview_data[name] = f"{s.font_name} / {s.font_size}pt / 자간{s.letter_spacing}% / 장평{s.char_width}%"
        for k, v in preview_data.items():
            st.text(f"  {k}: {v}")


# ══════════════════════════════════════════════
# 번호 탭
# ══════════════════════════════════════════════

def _render_numbering_tab(config: FullConfig) -> None:
    st.markdown("### 번호부여 규칙")

    FORMAT_LABELS = {
        "decimal_dot": "1. 2. 3.",
        "korean_ga_dot": "가. 나. 다.",
        "paren_decimal": "(1) (2) (3)",
        "paren_korean_ga": "(가) (나) (다)",
        "decimal_paren": "1) 2) 3)",
        "korean_ga_paren": "가) 나) 다)",
        "circled_decimal": "① ② ③",
        "lower_alpha": "a. b. c.",
        "upper_alpha": "A. B. C.",
        "lower_roman": "i. ii. iii.",
        "upper_roman": "I. II. III.",
    }

    for i, level in enumerate(config.numbering.levels):
        col1, col2 = st.columns([1, 3])
        with col1:
            st.markdown(f"**레벨 {level.level}**")
        with col2:
            fmt_options = list(FORMAT_LABELS.keys())
            fmt_labels = list(FORMAT_LABELS.values())
            current_idx = fmt_options.index(level.format.value) if level.format.value in fmt_options else 0
            new_fmt = st.selectbox(
                f"형식 (레벨 {level.level})",
                fmt_options,
                index=current_idx,
                format_func=lambda x: FORMAT_LABELS.get(x, x),
                key=f"num_{i}",
            )
            config.numbering.levels[i].format = NumberFormat(new_fmt)

    st.divider()
    st.markdown("#### 들여쓰기")
    new_indent = st.slider(
        "레벨당 들여쓰기 (mm)", 0.0, 30.0,
        config.numbering.indent.per_level_mm, 0.5,
    )
    config.numbering.indent.per_level_mm = new_indent
    st.session_state.config = config


# ══════════════════════════════════════════════
# 표 탭
# ══════════════════════════════════════════════

def _render_table_tab(config: FullConfig, loader: ConfigLoader) -> None:
    st.markdown("### 표 스타일 갤러리")
    st.caption("원하는 표 스타일을 선택하세요.")

    templates = loader.list_table_templates() or [
        "default", "striped", "minimal", "official", "grid", "borderless"
    ]

    TEMPLATE_DESC = {
        "default": "🔵 기본 — 파란 헤더, 검은 실선",
        "striped": "🔵 줄무늬 — 교대 행 색상",
        "minimal": "⬜ 미니멀 — 상하 선만",
        "official": "⬛ 공문서 — 회색 헤더, 검은 실선",
        "grid": "🔳 격자 — 모든 셀 테두리",
        "borderless": "🔲 보더리스 — 테두리 없음, 행 음영",
    }

    cols = st.columns(3)
    for i, tmpl in enumerate(templates):
        with cols[i % 3]:
            desc = TEMPLATE_DESC.get(tmpl, tmpl)
            if st.button(desc, key=f"tbl_{tmpl}", use_container_width=True):
                try:
                    ts = loader.load_table_template(tmpl)
                    config.table_templates.default_template = tmpl
                    config.table_templates.templates[tmpl] = ts
                    st.session_state.config = config
                    st.success(f"표 스타일 '{tmpl}' 선택됨")
                except FileNotFoundError:
                    st.warning(f"'{tmpl}' 템플릿 파일을 찾을 수 없습니다.")

    st.divider()
    st.info(f"현재 선택: **{config.table_templates.default_template}**")


# ══════════════════════════════════════════════
# 문서규격 탭
# ══════════════════════════════════════════════

def _render_layout_tab(config: FullConfig) -> None:
    st.markdown("### 문서 규격")

    col1, col2 = st.columns(2)

    with col1:
        st.markdown("#### 용지")
        paper_type = st.selectbox(
            "용지 크기", ["A4", "B5", "Letter"],
            index=["A4", "B5", "Letter"].index(config.document_layout.paper_size.type),
        )
        orientation = st.selectbox(
            "방향", ["세로 (portrait)", "가로 (landscape)"],
            index=0 if config.document_layout.paper_size.orientation == "portrait" else 1,
        )
        config.document_layout.paper_size.type = paper_type
        config.document_layout.paper_size.orientation = "portrait" if "세로" in orientation else "landscape"

    with col2:
        st.markdown("#### 여백 (mm)")
        m = config.document_layout.margins
        m.top = st.number_input("위", value=m.top, min_value=0.0, max_value=100.0, step=1.0)
        m.bottom = st.number_input("아래", value=m.bottom, min_value=0.0, max_value=100.0, step=1.0)
        m.left = st.number_input("왼쪽", value=m.left, min_value=0.0, max_value=100.0, step=1.0)
        m.right = st.number_input("오른쪽", value=m.right, min_value=0.0, max_value=100.0, step=1.0)

    st.divider()
    st.markdown("#### 머릿말 / 꼬릿말")

    col_h, col_f = st.columns(2)
    with col_h:
        h = config.document_layout.header
        h.enabled = st.checkbox("머릿말 사용", h.enabled)
        if h.enabled:
            h.text = st.text_input("머릿말 내용", h.text)
            h.align = st.selectbox("머릿말 정렬", ["left", "center", "right"],
                                   index=["left", "center", "right"].index(h.align), key="h_align")

    with col_f:
        f = config.document_layout.footer
        f.enabled = st.checkbox("꼬릿말 사용", f.enabled)
        if f.enabled:
            f.text = st.text_input("꼬릿말 내용 ({page}=페이지번호)", f.text)
            f.align = st.selectbox("꼬릿말 정렬", ["left", "center", "right"],
                                   index=["left", "center", "right"].index(f.align), key="f_align")

    st.session_state.config = config


# ══════════════════════════════════════════════
# 메타데이터 탭
# ══════════════════════════════════════════════

def _render_metadata_tab(config: FullConfig) -> None:
    st.markdown("### 문서 메타데이터")
    st.caption("보고서 표지 및 머릿말에 표시됩니다.")

    config.metadata.title = st.text_input("보고서 제목", config.metadata.title)
    config.metadata.author = st.text_input("작성자", config.metadata.author)
    config.metadata.department = st.text_input("부서", config.metadata.department)

    date_auto = st.checkbox("작성일 자동 (오늘)", config.metadata.date == "auto")
    if date_auto:
        config.metadata.date = "auto"
        st.info(f"📅 오늘 날짜: {date.today().strftime('%Y. %m. %d.')}")
    else:
        config.metadata.date = st.text_input("작성일", "2026. 4. 22.")

    config.metadata.classification = st.selectbox(
        "보안등급",
        ["일반", "대외비", "비밀", "극비"],
        index=["일반", "대외비", "비밀", "극비"].index(config.metadata.classification),
    )

    st.session_state.config = config


# ══════════════════════════════════════════════
# 설정 저장/불러오기
# ══════════════════════════════════════════════

def _save_config(loader: ConfigLoader) -> None:
    """현재 설정을 JSON으로 다운로드."""
    config: FullConfig = st.session_state.get("config", FullConfig())
    json_str = config.model_dump_json(indent=2)
    st.sidebar.download_button(
        "📥 설정 JSON 다운로드",
        data=json_str,
        file_name="md2hwp_config.json",
        mime="application/json",
        use_container_width=True,
    )


def _load_config(uploaded_file, loader: ConfigLoader) -> None:
    """업로드된 JSON에서 설정 로드."""
    try:
        import json
        data = json.loads(uploaded_file.read().decode("utf-8"))
        config = FullConfig(**data)
        st.session_state.config = config
        st.sidebar.success("✅ 설정 불러오기 완료")
    except Exception as e:
        st.sidebar.error(f"설정 로드 실패: {e}")


if __name__ == "__main__":
    main()
