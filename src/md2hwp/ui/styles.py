"""PyQt6용 마스터 테마 스타일시트 (가독성 강화 버전)."""

def get_style_sheet(dark_mode=False):
    if dark_mode:
        # ── 프리미엄 다크 모드 (고대비) ──
        bg_main = "#121212"
        bg_side = "#1e1e1e"
        bg_card = "#242424"
        text_main = "#ffffff"
        text_sub = "#e0e0e0"
        accent = "#00a8ff"
        border = "#333333"
        input_bg = "#2d2d2d"
    else:
        # ── 클래식 라이트 모드 ──
        bg_main = "#f5f6f7"
        bg_side = "#1e272e"
        bg_card = "#ffffff"
        text_main = "#2d3436"
        text_sub = "#636e72"
        accent = "#0984e3"
        border = "#dcdde1"
        input_bg = "#ffffff"

    return f"""
    QMainWindow {{ background-color: {bg_main}; }}
    QWidget {{ font-family: 'Malgun Gothic', sans-serif; color: {text_main}; }}

    /* 알림창 (QMessageBox) - 가독성 극대화 */
    QMessageBox {{
        background-color: {bg_card};
        border: 2px solid {accent};
    }}
    QMessageBox QLabel {{
        color: {text_main};
        font-size: 11pt;
        font-weight: 600;
        min-width: 300px;
        padding: 20px;
    }}
    QMessageBox QPushButton {{
        background-color: {accent};
        color: white;
        border-radius: 4px;
        padding: 8px 20px;
        font-weight: bold;
        min-width: 80px;
    }}
    QMessageBox QPushButton:hover {{
        background-color: #0097e6;
    }}

    #sidebar {{
        background-color: {bg_side};
        min-width: 220px;
    }}
    #sidebar QLabel {{
        color: #ffffff;
        font-weight: 800;
        font-size: 15pt;
        padding: 30px 20px;
        background-color: {accent};
    }}
    #sidebar QPushButton {{
        background-color: transparent;
        color: #dfe6e9;
        border: none;
        padding: 18px 25px;
        text-align: left;
        font-size: 11pt;
    }}
    #sidebar QPushButton:checked {{
        background-color: #2d3436;
        color: {accent};
        border-left: 6px solid {accent};
        font-weight: bold;
    }}

    #main_container {{ background-color: {bg_main}; padding: 20px; }}

    QGroupBox {{
        background-color: {bg_card};
        border: 1px solid {border};
        border-radius: 15px;
        margin-top: 25px;
        font-weight: bold;
        padding-top: 25px;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 25px;
        padding: 5px 15px;
        background-color: {bg_card};
        border: 1px solid {border};
        border-radius: 6px;
        color: {accent};
    }}

    .primary-btn {{
        background-color: {accent};
        color: white;
        border: none;
        border-radius: 10px;
        font-size: 12pt;
    }}
    .primary-btn:hover {{ background-color: #0097e6; }}

    #drop_area {{
        background-color: {input_bg};
        border: 2px dashed {accent};
        border-radius: 20px;
        color: {text_sub};
        font-size: 13pt;
        margin: 15px;
    }}

    QLineEdit, QComboBox, QListWidget, QProgressBar {{
        background-color: {input_bg};
        border: 1px solid {border};
        border-radius: 8px;
        padding: 10px;
        color: {text_main};
    }}
    """
