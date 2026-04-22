"""Streamlit UI for md2hwp.

This UI intentionally uses the same conversion path as CLI
for single conversion: `convert_single(...)`.
"""

from __future__ import annotations

import json
import uuid
from datetime import date
from pathlib import Path

import streamlit as st

from md2hwp.config.loader import ConfigLoader
from md2hwp.config.models import FullConfig
from md2hwp.converter.batch import convert_batch, convert_merge, convert_single


TMP_DIR = Path.cwd() / ".md2hwp_tmp"


def _init_config(loader: ConfigLoader) -> FullConfig:
    if "config" not in st.session_state:
        st.session_state.config = loader.build_config(
            style_preset="formal",
            numbering_preset="official",
            report_template=None,
        )
    return st.session_state.config


def _apply_presets(loader: ConfigLoader) -> None:
    style_presets = loader.list_style_presets() or ["formal", "modern", "academic"]
    numbering_presets = loader.list_numbering_presets() or ["official", "academic"]
    templates = loader.list_report_templates()

    st.sidebar.markdown("### Presets")
    style = st.sidebar.selectbox("Style", style_presets, key="preset_style")
    numbering = st.sidebar.selectbox("Numbering", numbering_presets, key="preset_numbering")
    template_options = ["(none)"] + templates
    template = st.sidebar.selectbox("Report template", template_options, key="preset_template")

    if st.sidebar.button("Apply presets", use_container_width=True):
        st.session_state.config = loader.build_config(
            style_preset=style,
            numbering_preset=numbering,
            report_template=None if template == "(none)" else template,
        )
        st.sidebar.success("Presets applied")


def _load_config_from_upload(uploaded_file) -> None:
    try:
        data = json.loads(uploaded_file.read().decode("utf-8"))
        st.session_state.config = FullConfig(**data)
        st.sidebar.success("Config loaded")
    except Exception as exc:
        st.sidebar.error(f"Failed to load config: {exc}")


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


def _render_convert_tab(config: FullConfig) -> None:
    st.subheader("Convert")
    mode = st.radio("Mode", ["Single", "Batch", "Merge"], horizontal=True)

    if mode == "Single":
        uploaded = st.file_uploader("Upload markdown", type=["md", "txt"])
        if uploaded:
            md_text = uploaded.read().decode("utf-8", errors="replace")
            with st.expander("Preview markdown", expanded=False):
                st.code(md_text[:4000], language="markdown")

            if st.button("Convert", type="primary", use_container_width=True):
                try:
                    with st.spinner("Converting..."):
                        out_name, out_bytes = _single_convert_bytes(md_text, uploaded.name, config)
                    st.download_button(
                        "Download HWPX",
                        data=out_bytes,
                        file_name=out_name,
                        mime="application/hwp+zip",
                        use_container_width=True,
                    )
                    st.success(f"Conversion complete: {out_name}")
                except Exception as exc:
                    st.error(f"Conversion failed: {exc}")

    elif mode == "Batch":
        input_dir = st.text_input("Input folder", placeholder=r"C:\docs\reports")
        output_dir_text = st.text_input("Output folder (optional)", placeholder=r"C:\docs\reports\hwpx_output")

        if st.button("Run batch", type="primary", use_container_width=True):
            if not input_dir:
                st.error("Input folder is required.")
                return

            in_path = Path(input_dir)
            out_path = Path(output_dir_text) if output_dir_text else in_path / "hwpx_output"
            if not in_path.exists() or not in_path.is_dir():
                st.error("Input folder is invalid.")
                return

            with st.spinner("Running batch conversion..."):
                results = convert_batch(in_path, out_path, config)
            st.success(f"Completed: {len(results)} files -> {out_path}")

    else:  # Merge
        input_dir = st.text_input("Input folder", placeholder=r"C:\docs\chapters", key="merge_input")
        output_name = st.text_input("Output filename", value="merged_report.hwpx")
        sort_key = st.selectbox("Sort", ["name", "modified"])

        if st.button("Run merge", type="primary", use_container_width=True):
            if not input_dir:
                st.error("Input folder is required.")
                return

            in_path = Path(input_dir)
            if not in_path.exists() or not in_path.is_dir():
                st.error("Input folder is invalid.")
                return

            out_path = in_path / output_name
            with st.spinner("Running merge conversion..."):
                result = convert_merge(in_path, out_path, config, sort_key=sort_key)
            st.success(f"Merge complete: {result}")


def _render_metadata_tab(config: FullConfig) -> None:
    st.subheader("Metadata")
    config.metadata.title = st.text_input("Title", value=config.metadata.title)
    config.metadata.author = st.text_input("Author", value=config.metadata.author)
    config.metadata.department = st.text_input("Department", value=config.metadata.department)

    auto_date = st.checkbox("Use today's date", value=(config.metadata.date == "auto"))
    if auto_date:
        config.metadata.date = "auto"
        st.caption(f"Date: {date.today():%Y. %m. %d.}")
    else:
        config.metadata.date = st.text_input("Date", value=config.metadata.date or "")

    config.metadata.classification = st.selectbox(
        "Classification",
        ["일반", "대외비", "비밀", "극비"],
        index=["일반", "대외비", "비밀", "극비"].index(config.metadata.classification),
    )

    st.session_state.config = config


def _render_raw_config_editor(config: FullConfig) -> None:
    st.subheader("Raw Config JSON")
    if "raw_config_text" not in st.session_state:
        st.session_state.raw_config_text = config.model_dump_json(indent=2)

    raw_text = st.text_area(
        "Edit JSON directly",
        value=st.session_state.raw_config_text,
        height=320,
    )

    col_apply, col_reset = st.columns(2)
    with col_apply:
        if st.button("Apply JSON", use_container_width=True):
            try:
                data = json.loads(raw_text)
                st.session_state.config = FullConfig(**data)
                st.session_state.raw_config_text = st.session_state.config.model_dump_json(indent=2)
                st.success("Config JSON applied")
            except Exception as exc:
                st.error(f"Invalid JSON config: {exc}")

    with col_reset:
        if st.button("Reset editor from current config", use_container_width=True):
            st.session_state.raw_config_text = st.session_state.config.model_dump_json(indent=2)
            st.info("Editor reset")


def main() -> None:
    st.set_page_config(page_title="md2hwp UI", page_icon="📝", layout="wide")

    loader = ConfigLoader()
    config = _init_config(loader)

    with st.sidebar:
        st.markdown("## md2hwp")
        st.caption("Markdown to HWPX")

        uploaded_config = st.file_uploader("Load config JSON", type=["json"])
        if uploaded_config is not None:
            _load_config_from_upload(uploaded_config)
            config = st.session_state.config

        _apply_presets(loader)

        st.download_button(
            "Download current config JSON",
            data=st.session_state.config.model_dump_json(indent=2),
            file_name="md2hwp_config.json",
            mime="application/json",
            use_container_width=True,
        )

    tabs = st.tabs(["Convert", "Metadata", "Raw JSON"])
    with tabs[0]:
        _render_convert_tab(st.session_state.config)
    with tabs[1]:
        _render_metadata_tab(st.session_state.config)
    with tabs[2]:
        _render_raw_config_editor(st.session_state.config)


if __name__ == "__main__":
    main()
