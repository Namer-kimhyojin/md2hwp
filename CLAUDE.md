# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```powershell
# Install (editable + dev deps)
.venv/Scripts/python.exe -m pip install -e ".[dev]"

# Run GUI (auto-creates venv if missing)
.\run-ui.ps1

# Run tests
pytest tests/

# CLI conversion
md2hwp convert input.md output.hwpx --style formal --numbering official

# Inspect HWPX output XML (for debugging)
python -c "import zipfile; z=zipfile.ZipFile('out.hwpx'); print(z.read('Contents/header.xml').decode())"
```

## Architecture

```
MD text
  → normalize_markdown()        # src/md2hwp/preprocessor.py
  → parse_markdown()            # src/md2hwp/parser.py  → AST (MarkdownDoc)
  → HwpxBuilder.build()         # src/md2hwp/converter/engine.py
      ├── python-hwpx API       # primary path
      └── XML fallback          # lxml direct manipulation
  → _apply_document_layout()    # sets page margins, paper size from layout JSON
  → _strip_outline_from_header()# MUST be called before save — see Critical below
  → doc.save_to_path()
```

**Config system** (`src/md2hwp/config/`):
- `ConfigLoader.build_config()` assembles `FullConfig` (Pydantic) from JSON presets
- Preset directories: `configs/presets/style_*.json`, `configs/presets/numbering_*.json`, `configs/layouts/`, `configs/tables/`
- User overrides saved to `configs/user/default_config.json`
- UI state (last-used preset selections) in `configs/user/ui_state.json`

**Models** (`src/md2hwp/config/models.py`):
- `NumberingLevel`: per-level OL/UL config including `list_type: "auto"|"ol"|"ul"`
- `StyleConfig`: heading1–6 + body/body2/body3/body4 character styles (`CharStyle`)
- `FullConfig`: top-level container with `numbering`, `style`, `layout`, `table` sub-configs

**GUI** (`src/md2hwp/app.py`): Streamlit app. Expander per numbering level shows `[OL]`/`[UL]`/`[AUTO]` tag in header. Each level has a radio for `list_type` (auto/ol/ul) and separate OL/UL sections.

## Critical: HWPX Outline Numbering

`base.hwpx` is the template python-hwpx rebuilds from on **every** `doc.save_to_path()` call. Direct file patches to `base.hwpx` do not persist across saves.

To prevent HWP's built-in 개요번호 (outline auto-numbering `1.`, `1.1.`, ...) from appearing in output:

1. `_apply_document_layout()` sets `outlineShapeIDRef="0"` on all `secPr` elements
2. `_strip_outline_from_header()` must be called **after** `_apply_document_layout()` and **before** `doc.save_to_path()` — it sets all `heading type=OUTLINE` → `NONE` and removes `paraHead` from numbering blocks in the in-memory doc headers

These two steps together eliminate all three sources of outline numbering in HWPX.

## Numbering Logic

- `_get_list_type(depth)`: returns `list_type` for the level config at `depth`
- `_process_ordered_list_routed()` / `_process_unordered_list_routed()`: check `list_type` and route to OL or UL processing
- `_use_business_hierarchy_prefixes()`: checks ONLY `config.numbering.use_business_symbols` (not `apply_hanging_indent`)
- `_body_style_for_depth(depth)`: depth 1→body, 2→body2, 3→body3, 4+→body4
- Auto-mode heading: if text already has a number-like prefix (`가.`, `1.` etc.), preserve as-is; do not strip and re-number

## HWP Unit Conversions

- 1 mm = 283.465 HWP units
- pt → mm: divide by 2.835
- Margins/spacing in JSON configs are in mm; engine converts to HWP units internally
