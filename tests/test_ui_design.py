"""原生 Qt 交互回归，数据与缓存全部使用临时目录。"""
import os
import sys
from pathlib import Path

import pytest
from PySide6.QtCore import QAbstractAnimation, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from photocrate.ui import motion, theme
from photocrate.ui.widgets.deco import TacButton, SegProgress


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _wait_until(cond, ms: int = 1500) -> bool:
    """等到条件成立（最多 ms 毫秒）。不用固定的等待时间：16 ms 一次的动画定时器在机器忙时会晚一拍，
    固定等 30 / 250 ms 再断言会时好时坏。"""
    for _ in range(ms // 10):
        if cond():
            return True
        QTest.qWait(10)
    return bool(cond())


def test_motion_finishes_when_hidden_or_disabled(app):
    widget = QWidget()
    widget.show()
    QTest.qWait(20)
    motion.set_enabled(True)
    value = motion.Motion(widget, duration=200)
    value.to(1)
    assert _wait_until(lambda: value.value > 0, 150)
    assert value.value < 1
    widget.hide()
    assert value.value == 1
    assert value.animation.state() == QAbstractAnimation.State.Stopped
    widget.show()
    value.to(0)
    motion.set_enabled(False)
    assert value.value == 0
    assert value.animation.state() == QAbstractAnimation.State.Stopped
    widget.close()
    motion.set_enabled(True)


def test_button_activation_and_progress_are_not_driven_by_animation(app):
    button = TacButton("开始扫描", "primary")
    clicked = []
    button.clicked.connect(lambda: clicked.append(True))
    button.show()
    button.setFocus()
    QTest.keyClick(button, Qt.Key.Key_Space)
    assert clicked == [True]
    button.setEnabled(False)
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert clicked == [True]
    progress = SegProgress()
    progress.show()
    progress.set_value(.42)
    progress.busy = True
    progress.tick()
    assert progress.value == .42
    progress.hide()
    phase = progress._phase
    progress.tick()
    assert progress._phase == phase
    button.close()
    progress.close()


@pytest.mark.parametrize("name", ["light", "dark"])
def test_tactical_button_mouse_and_keyboard_focus(app, tmp_path, monkeypatch, name):
    from PySide6.QtWidgets import QVBoxLayout
    monkeypatch.setenv("PHOTOCRATE_HOME", str(tmp_path))
    theme.apply(app, name)
    host = QWidget()
    layout = QVBoxLayout(host)
    first, button = TacButton("清除选择"), TacButton("全选")
    layout.addWidget(first)
    layout.addWidget(button)
    clicks = []
    button.clicked.connect(lambda: clicks.append(True))
    host.show()
    host.activateWindow()
    QTest.qWait(50)
    try:
        first.setFocus(Qt.FocusReason.TabFocusReason)
        QTest.keyClick(first, Qt.Key.Key_Tab)
        assert button.hasFocus() and button._focus_visible
        keyboard = button.grab().toImage()
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        assert button.hasFocus() and not button._focus_visible
        assert clicks == [True]
        mouse = button.grab().toImage()
        assert mouse != keyboard
        QTest.keyClick(button, Qt.Key.Key_Space)
        assert button._focus_visible and clicks == [True, True]
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        assert not button._focus_visible and clicks == [True, True, True]
    finally:
        host.close()


@pytest.mark.parametrize("name", ["light", "dark"])
def test_native_pages_navigation_and_motion_preference(app, tmp_path, monkeypatch, name):
    monkeypatch.setenv("PHOTOCRATE_HOME", str(tmp_path))
    from photocrate.bootstrap import bootstrap
    from photocrate.config import Settings
    from photocrate.core.library import Library
    from photocrate.ops.journal import Journal
    from photocrate.ui.context import AppContext
    from photocrate.ui.main_window import MainWindow

    settings = bootstrap(Settings(tmp_path / "settings.json"), load_user_plugins=False)
    settings.set("theme", name)
    theme.apply(app, name)
    ctx = AppContext(settings, Library(settings), Journal(tmp_path / "journal.db"))
    window = MainWindow(ctx)
    try:
        window.resize(1480, 920)
        window.show()
        QTest.qWait(450)
        window.nav.setFocus()
        QTest.keyClick(window.nav, Qt.Key.Key_Down)
        assert window.stack.currentIndex() == 1
        no_veil = lambda: not window.stack.findChildren(motion.PageVeil)   # noqa: E731
        assert _wait_until(no_veil)
        # 快速切换后只留下最终页面，不留下旧截图遮住交互。
        window.go(2)
        window.go(4)
        assert _wait_until(no_veil)
        assert window.stack.currentIndex() == 4
        page = window.page("settings")
        window.go(window.page_ids.index("settings"))
        assert _wait_until(no_veil)
        page.motion_toggle.click()
        assert settings.get("ui_motion") is False
        assert Settings(tmp_path / "settings.json").get("ui_motion") is False
        window.go(0)
        assert window.nav.marker.value == 0
        assert not window.stack.findChildren(motion.PageVeil)
        for width, height in ((1480, 920), (1180, 720)):
            window.resize(width, height)
            for i in range(len(window.pages)):
                window.go(i)
                app.processEvents()
                assert window.stack.currentWidget().isVisible()
                assert window.nav.top + len(window.nav.items) * window.nav.row_h <= window.nav.height()
            window.go(0)
            app.processEvents()
            source = window.page("source")
            assert source.c_total.geometry().bottom() < source.c_date.geometry().top()
            assert source.c_date.height() == 92
        window.go(window.page_ids.index("settings"))
        app.processEvents()
        screenshot = tmp_path / f"settings-{name}.png"
        assert window.grab().save(str(screenshot))
    finally:
        window.close()
        motion.set_enabled(True)


def test_hidden_pages_refresh_when_shown_not_on_every_library_change(app, tmp_path, monkeypatch):
    """照片库变了：看不见的页面先不重算（几万张时每页几十到几百毫秒），切过去时显示的是最新数据。"""
    monkeypatch.setenv("PHOTOCRATE_HOME", str(tmp_path))
    from photocrate.bootstrap import bootstrap
    from photocrate.config import Settings
    from photocrate.core.library import Library
    from photocrate.core.models import MemberFile, PhotoGroup
    from photocrate.ops.journal import Journal
    from photocrate.ui.context import AppContext
    from photocrate.ui.main_window import MainWindow

    settings = bootstrap(Settings(tmp_path / "settings.json"), load_user_plugins=False)
    ctx = AppContext(settings, Library(settings), Journal(tmp_path / "journal.db"))
    window = MainWindow(ctx)
    try:
        window.resize(1480, 920)
        window.show()
        app.processEvents()
        overview = window.page("overview")
        calls = []
        real = overview.refresh
        monkeypatch.setattr(overview, "refresh", lambda: (calls.append(1), real()))
        ctx.library.groups = [PhotoGroup(i, [MemberFile(str(tmp_path / f"IMG_{i}.JPG"), "jpeg", 10, 20)],
                                         str(tmp_path / f"IMG_{i}.JPG")) for i in range(3)]
        window.go(0)
        app.processEvents()
        ctx.library_changed.emit()
        ctx.files_changed.emit()
        assert calls == [] and overview.c_total.value != "3"  # 「统计」页看不见：没算
        window.go(window.page_ids.index("overview"))
        assert calls and overview.c_total.value == "3"        # 切过去：按最新的照片库算
        calls.clear()
        ctx.library_changed.emit()
        assert calls == [1]                                   # 正在看：照常立刻刷新
    finally:
        window.close()
