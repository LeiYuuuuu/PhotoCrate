from __future__ import annotations

from PySide6.QtWidgets import QVBoxLayout, QWidget

from ..context import AppContext
from ..widgets.deco import SectionHeader


class Page(QWidget):
    page_id = ""
    index = "00"
    title = ""
    en = ""
    sub = ""

    def __init__(self, ctx: AppContext, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.setObjectName("PageRoot")
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(26, 16, 26, 18)
        self.root.setSpacing(12)
        self.header = SectionHeader(self.index, self.title, self.en, self.sub)
        self.root.addWidget(self.header)

    def on_show(self) -> None:
        """切换到本页时调用。"""

    def hidden_in_window(self) -> bool:
        """本页所在的窗口开着，但本页没在显示（切到了别的页面 / 修图模式）。"""
        w = self.window()
        return w is not self and w.isVisible() and not self.isVisible()

    def refresh_if_shown(self, *_) -> None:
        """接“照片库 / 文件变了”的信号用：看不见的页面先不算（几万张时每页都要几十到几百毫秒），
        切回来时 on_show 会重新 refresh。只给 on_show 里会调用 refresh 的页面用。"""
        if not self.hidden_in_window():
            self.refresh()
