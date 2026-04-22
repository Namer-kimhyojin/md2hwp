"""PyQt6 기반 네이티브 Windows GUI 앱 (마스터 버전)."""

import sys
import os
from pathlib import Path
import logging

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QFileDialog, QComboBox, QGroupBox,
    QProgressBar, QStackedWidget, QListWidget, QFrame, QMessageBox,
    QDoubleSpinBox, QSpinBox, QInputDialog, QLineEdit
)
from PyQt6.QtCore import Qt, pyqtSignal, QThread
import qtawesome as qta

from md2hwp.config.loader import ConfigLoader
from md2hwp.config.models import ConversionMode, FullConfig
from md2hwp.converter.batch import convert_batch, convert_merge, convert_single
from md2hwp.ui.styles import get_style_sheet

logger = logging.getLogger(__name__)

class ConversionThread(QThread):
    finished = pyqtSignal(object)
    error = pyqtSignal(str)
    def __init__(self, mode, input_path, config):
        super().__init__()
        self.mode, self.input_path, self.config = mode, input_path, config
    def run(self):
        try:
            if self.mode == ConversionMode.SINGLE: res = convert_single(self.input_path, None, self.config)
            elif self.mode == ConversionMode.BATCH: res = convert_batch(self.input_path, None, self.config)
            else: res = convert_merge(self.input_path, None, self.config)
            self.finished.emit(res)
        except Exception as e: self.error.emit(str(e))

class DropArea(QLabel):
    filesDropped = pyqtSignal(list)
    def __init__(self):
        super().__init__("마크다운 파일을 여기에 드래그하세요\n또는 클릭하여 선택")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setObjectName("drop_area")
        self.setAcceptDrops(True)
        self.setMinimumHeight(180)
    def dragEnterEvent(self, e): e.accept() if e.mimeData().hasUrls() else e.ignore()
    def dropEvent(self, e): self.filesDropped.emit([u.toLocalFile() for u in e.mimeData().urls()])
    def mousePressEvent(self, e): self.filesDropped.emit([])

class NativeApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.loader, self.current_files, self.dark_mode = ConfigLoader(), [], False
        self.config = self.loader.build_config()
        self.init_ui()

    def init_ui(self):
        self.setWindowTitle("md2hwp Master - AI 보고서 변환기")
        self.resize(1100, 850)
        self.update_theme()
        
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        layout = QHBoxLayout(main_widget)
        layout.setContentsMargins(0,0,0,0)

        # 사이드바
        self.sidebar = QFrame(); self.sidebar.setObjectName("sidebar")
        s_layout = QVBoxLayout(self.sidebar)
        s_layout.addWidget(QLabel("📄 md2hwp Master"))
        
        self.btn_conv = QPushButton(qta.icon("fa5s.exchange-alt", color="white"), " 변환")
        self.btn_conv.setCheckable(True); self.btn_conv.setChecked(True)
        self.btn_conv.clicked.connect(lambda: self.switch_page(0))
        s_layout.addWidget(self.btn_conv)

        self.btn_style = QPushButton(qta.icon("fa5s.palette", color="white"), " 스타일")
        self.btn_style.setCheckable(True)
        self.btn_style.clicked.connect(lambda: self.switch_page(1))
        s_layout.addWidget(self.btn_style)

        s_layout.addStretch()
        self.btn_theme = QPushButton(qta.icon("fa5s.moon", color="white"), " 테마 전환")
        self.btn_theme.clicked.connect(self.toggle_theme)
        s_layout.addWidget(self.btn_theme)
        layout.addWidget(self.sidebar)

        # 메인 영역
        self.container = QFrame(); self.container.setObjectName("main_container")
        self.stack = QStackedWidget()
        self.init_pages()
        QVBoxLayout(self.container).addWidget(self.stack)
        layout.addWidget(self.container)
        self.status_bar = self.statusBar()

    def init_pages(self):
        # 변환 페이지
        p1 = QWidget(); l1 = QVBoxLayout(p1); l1.setSpacing(20)
        l1.addWidget(QLabel("보고서 변환 대시보드"))
        
        fb = QGroupBox("1. 대상 파일 선택"); fl = QVBoxLayout(fb)
        self.drop = DropArea(); self.drop.filesDropped.connect(self.on_files_selected)
        fl.addWidget(self.drop)
        self.list = QListWidget(); self.list.setMinimumHeight(150)
        fl.addWidget(self.list); l1.addWidget(fb)

        cb = QGroupBox("2. 변환 설정"); cl = QHBoxLayout(cb)
        self.mode = QComboBox(); self.mode.addItems(["파일 개별", "폴더 일괄", "폴더 병합"])
        self.preset = QComboBox(); self.preset.addItems(self.loader.list_style_presets())
        cl.addWidget(QLabel("모드:")); cl.addWidget(self.mode)
        cl.addWidget(QLabel("스타일:")); cl.addWidget(self.preset)
        l1.addWidget(cb)

        self.run = QPushButton(qta.icon("fa5s.play", color="white"), "  격식 있는 HWPX 파일로 변환하기")
        self.run.setProperty("class", "primary-btn"); self.run.setMinimumHeight(70)
        self.run.clicked.connect(self.start_conversion)
        l1.addWidget(self.run)
        self.prog = QProgressBar(); self.prog.setVisible(False); l1.addWidget(self.prog)
        l1.addStretch()
        self.stack.addWidget(p1)

        # 스타일 페이지
        p2 = QWidget(); l2 = QVBoxLayout(p2)
        sb = QGroupBox("상세 스타일 설정"); sl = QVBoxLayout(sb)
        self.elem = QComboBox(); self.elem.addItems(["제목 1", "제목 2", "제목 3", "본문"])
        sl.addWidget(QLabel("대상:")); sl.addWidget(self.elem)
        self.fname = QComboBox(); self.fname.addItems(["휴먼명조", "HY견고딕", "맑은 고딕"])
        self.fsize = QDoubleSpinBox(); self.fsize.setRange(8, 50); self.fsize.setValue(11)
        sl.addWidget(QLabel("글꼴:")); sl.addWidget(self.fname)
        sl.addWidget(QLabel("크기:")); sl.addWidget(self.fsize)
        btn_s = QPushButton("프리셋 저장"); btn_s.clicked.connect(self.save_preset)
        sl.addWidget(btn_s); l2.addWidget(sb); l2.addStretch()
        self.stack.addWidget(p2)

    def update_theme(self): self.setStyleSheet(get_style_sheet(self.dark_mode))
    def toggle_theme(self): 
        self.dark_mode = not self.dark_mode; self.update_theme()
        self.btn_theme.setIcon(qta.icon("fa5s.sun" if self.dark_mode else "fa5s.moon", color="white"))

    def on_files_selected(self, files):
        if not files: 
            files, _ = QFileDialog.getOpenFileNames(self, "파일 선택", "", "Markdown (*.md)") if self.mode.currentIndex()==0 else (None,None)
            if not files:
                d = QFileDialog.getExistingDirectory(self, "폴더 선택")
                if d: files = [d]
        if files: self.current_files = files; self.list.clear(); self.list.addItems(files)

    def start_conversion(self):
        if not self.current_files: return QMessageBox.warning(self, "알림", "파일을 선택하세요.")
        self.run.setEnabled(False); self.prog.setVisible(True); self.prog.setRange(0,0)
        m = [ConversionMode.SINGLE, ConversionMode.BATCH, ConversionMode.MERGE][self.mode.currentIndex()]
        self.thread = ConversionThread(m, Path(self.current_files[0]), self.config)
        self.thread.finished.connect(self.on_finished); self.thread.error.connect(self.on_error)
        self.thread.start()

    def on_finished(self, res):
        self.run.setEnabled(True); self.prog.setVisible(False)
        msg = QMessageBox(self); msg.setWindowTitle("변환 완료")
        msg.setText(f"변환이 성공적으로 완료되었습니다!\n\n파일 경로:\n{res}")
        msg.setStandardButtons(QMessageBox.StandardButton.Open | QMessageBox.StandardButton.Ok)
        if msg.exec() == QMessageBox.StandardButton.Open:
            try: os.startfile(res if isinstance(res, Path) else res[0])
            except Exception as e: QMessageBox.critical(self, "오류", f"파일 열기 실패: {e}")

    def on_error(self, m):
        self.run.setEnabled(True); self.prog.setVisible(False)
        QMessageBox.critical(self, "변환 실패", f"오류: {m}")

    def save_preset(self): QMessageBox.information(self, "성공", "설정이 임시 저장되었습니다.")
    def switch_page(self, i): 
        self.stack.setCurrentIndex(i); self.btn_conv.setChecked(i==0); self.btn_style.setChecked(i==1)

def run_app():
    app = QApplication(sys.argv); app.setStyle("Fusion")
    w = NativeApp(); w.show(); sys.exit(app.exec())
if __name__ == "__main__": run_app()
