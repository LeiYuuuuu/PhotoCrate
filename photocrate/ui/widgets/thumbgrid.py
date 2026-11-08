"""缩略图网格：虚拟化列表（只绘制可见项），几千张也流畅。"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from collections import OrderedDict

from PySide6.QtCore import (QAbstractListModel, QModelIndex, QObject, QPoint, QRect, QRectF, QRunnable, QSize, Qt,
                            QThreadPool, QTimer, QUrl, Signal)
from PySide6.QtGui import (QAction, QColor, QDesktopServices, QFontMetrics, QGuiApplication, QImage, QPainter,
                           QPen, QPixmap, QPolygonF)
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QAbstractItemView, QListView, QMenu, QStyle, QStyledItemDelegate

from ...analyzers.builtin import FLAG_NAMES, LABEL_COLORS, LABEL_NAMES, blur_state, classify_color, place_label
from ...core.dates import DATE_SOURCE_LABELS
from .. import theme
from ..theme import font
from ...i18n import t as _t

GroupRole = Qt.ItemDataRole.UserRole + 1
LabelRole = Qt.ItemDataRole.UserRole + 2     # 可选的显示覆盖：{"name": 文件名, "tag": 格式标签}


class _ThumbJob(QRunnable):
    """后台线程里解码一张缩略图（QImage 可以在任意线程读；QPixmap 只能在界面线程建）。"""

    def __init__(self, cache: "PixmapCache", path: str):
        super().__init__()
        self.cache, self.path = cache, path
        self.setAutoDelete(True)

    def run(self) -> None:
        if self.path not in self.cache._pending:      # 早就滚过去了：不用再读
            return
        img = QImage(self.path)
        self.cache._bridge.ready.emit(self.path, img)


class _Bridge(QObject):
    ready = Signal(str, QImage)       # 从后台线程发出，排队回到界面线程


class PixmapCache(QObject):
    """缩略图（磁盘上的 360px JPG）→ QPixmap 的 LRU 缓存。

    网格绘制时用 get(path, budget=True)：一帧里先同步解码，花掉约 BUDGET_MS 之后剩下的交给后台线程，
    先画占位，读好了发 loaded 让网格重绘——快速拖动滚动条 / 跳到很久以前时不会每帧卡几百毫秒。
    """
    BUDGET_MS = 12.0
    MAX_PENDING = 400
    loaded = Signal()

    def __init__(self, cap: int = 900):
        super().__init__()
        self.cap = cap
        self._d: OrderedDict[str, QPixmap] = OrderedDict()
        self._bad: dict[str, float] = {}          # 读不出来的路径 → 时间（过一会儿再试，不必每帧都去碰磁盘）
        self._pending: OrderedDict[str, None] = OrderedDict()
        self._spent = 0.0
        self._seq = 0
        self._pool: QThreadPool | None = None
        self._bridge = _Bridge()
        self._bridge.ready.connect(self._on_ready)
        self._notify: QTimer | None = None
        self._checked_platform = False

    def get(self, path: str | None, budget: bool = False) -> QPixmap | None:
        if not path:
            return None
        pm = self._d.get(path)
        if pm is not None:
            self._d.move_to_end(path)
            return pm
        bad = self._bad.get(path)
        if bad is not None and time.monotonic() - bad < 10.0:
            return None
        if budget and not self._checked_platform:
            self._checked_platform = True
            # 无界面模式（自动化测试截图）：照旧同步读，截图里不会只有占位
            if ("BUDGET_MS" not in self.__dict__ and QGuiApplication.platformName() == "offscreen"
                    and not os.environ.get("PHOTOCRATE_ASYNC_THUMBS")):
                self.BUDGET_MS = float("inf")
        if budget and self._spent >= self.BUDGET_MS:
            self._request(path)
            return None
        t0 = time.perf_counter()
        pm = QPixmap(path)
        if budget:
            if self._spent == 0.0:
                QTimer.singleShot(0, self._reset_budget)      # 这一帧画完就清零
            self._spent += (time.perf_counter() - t0) * 1000.0
        return self._store(path, pm)

    def _reset_budget(self) -> None:
        self._spent = 0.0

    def _store(self, path: str, pm: QPixmap) -> QPixmap | None:
        if pm.isNull():
            self._bad[path] = time.monotonic()
            if len(self._bad) > 5000:
                self._bad.clear()
            return None
        self._bad.pop(path, None)
        self._d[path] = pm
        self._d.move_to_end(path)
        while len(self._d) > self.cap:
            self._d.popitem(last=False)
        return pm

    def _request(self, path: str) -> None:
        if path in self._pending:
            self._pending.move_to_end(path)
            return
        self._pending[path] = None
        while len(self._pending) > self.MAX_PENDING:           # 太旧的请求丢掉（后台任务看到不在表里就直接跳过）
            self._pending.popitem(last=False)
        if self._pool is None:
            self._pool = QThreadPool(self)
            self._pool.setMaxThreadCount(max(1, min(4, (os.cpu_count() or 2) - 1)))
        self._seq += 1
        self._pool.start(_ThumbJob(self, path), self._seq)     # 优先级递增：最新请求的（当前屏幕上的）先读

    def _on_ready(self, path: str, img: QImage) -> None:
        if self._pending.pop(path, "gone") == "gone":
            return
        self._store(path, QPixmap.fromImage(img) if not img.isNull() else QPixmap())
        if self._notify is None:
            self._notify = QTimer(self)
            self._notify.setSingleShot(True)
            self._notify.setInterval(15)
            self._notify.timeout.connect(self.loaded.emit)
        if not self._notify.isActive():
            self._notify.start()                                # 一批读好的合并成一次重绘

    def wait_idle(self, ms: int = 3000) -> None:
        """测试用：等后台读完并把结果收进缓存。"""
        from PySide6.QtCore import QCoreApplication
        end = time.monotonic() + ms / 1000
        while self._pending and time.monotonic() < end:
            QCoreApplication.processEvents()
            time.sleep(0.005)
        QCoreApplication.processEvents()

    def clear(self) -> None:
        self._d.clear()
        self._bad.clear()
        self._pending.clear()


PIXMAPS = PixmapCache()


class ScaledCache:
    """缩略图按格子大小平滑缩放后的结果（悬停 / 选择每次重绘都要画，不必每次重新缩放）。"""

    def __init__(self, cap: int = 600):
        self.cap = cap
        self._d: OrderedDict[tuple, QPixmap] = OrderedDict()

    def get(self, path: str, pm: QPixmap, size: QSize) -> QPixmap:
        key = (path, pm.cacheKey(), size.width(), size.height())
        sc = self._d.get(key)
        if sc is None:
            sc = pm.scaled(size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self._d[key] = sc
            while len(self._d) > self.cap:
                self._d.popitem(last=False)
        else:
            self._d.move_to_end(key)
        return sc


SCALED = ScaledCache()


class _Hooks(QObject):
    """主窗口安装的全局钩子：缩略图上打分 / 打开大图查看器。没装时退回“用系统程序打开”。"""
    repaint = Signal()

    def __init__(self):
        super().__init__()
        self.rate = None        # fn(gids, change)
        self.open = None        # fn(groups, index, widget)
        self.edit = None        # fn(group)：打开修图窗口
        self.merge = None       # fn(groups)：合并曝光（HDR）


HOOKS = _Hooks()


class ThumbModel(QAbstractListModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.groups: list = []

    def set_groups(self, groups: list, labels: dict | None = None) -> None:
        self.beginResetModel()
        self.groups = list(groups)
        self.labels = labels or {}
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.groups)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        g = self.groups[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return g.name
        if role == GroupRole:
            return g
        if role == LabelRole:
            return getattr(self, "labels", {}).get(g.gid)
        if role == Qt.ItemDataRole.ToolTipRole:
            return tooltip_for(g)
        return None


def tooltip_for(g, settings: dict | None = None) -> str:
    m = g.meta
    lines = [f"<b>{g.name}</b>", f"<span style='color:gray'>{g.folder}</span>"]
    if len(g.files) > 1:
        lines.append(_t("同组文件：") + _t("、").join(f.name for f in g.files if f.path != g.primary))
    if g.cross_folder:
        lines.append(_t("<span style='color:gray'>RAW 与 JPG 在不同文件夹（按文件名 + 拍摄时间配对）</span>"))
    d = g.date
    dd = g.feats.get("date") or {}
    tz = f" {dd['tz']}" if dd.get("tz") else ""
    lines.append(_t('日期：{0}{1}（{2}）', d.strftime('%Y-%m-%d %H:%M') if d else _t('未知'), tz, DATE_SOURCE_LABELS.get(g.date_source, '')))
    if dd.get("corrected"):
        from ...core.geotime import shift_label
        orig = dd.get("orig_dt", "").replace("T", " ")[:16]
        lines.append(_t('时间已校正 {0}，文件里记录的是 {1}', shift_label(int(dd.get('shift') or 0)) or _t('（仅时区）'), orig)
                     + (f" {dd['orig_tz']}" if dd.get("orig_tz") else ""))
    geo = g.feats.get("geo") or {}
    if geo.get("country") or geo.get("has_gps"):
        place = place_label(geo) or _t("未识别")
        if geo.get("source") == "track":
            from ...core.geotime import MATCH_KIND_LABELS
            gap = int(geo.get("match_gap_s") or 0)
            how = (_t('（{0}匹配：{1}，相差 {2} 分 {3} 秒）', MATCH_KIND_LABELS.get(geo.get('match_kind'), _t('轨迹')), geo.get('match_from', ''), gap // 60, gap % 60))
        else:
            how = {"manual": _t("（手动指定）"), "inferred": _t("（按时间推测）")}.get(geo.get("source"), "")
        lines.append(_t('地点：{0}{1}', place, how))
    if geo.get("lat") is not None and geo.get("source") in ("gps", "track"):
        lines.append(_t('GPS：{0:.5f}, {1:.5f}', geo['lat'], geo['lon']) + (_t("（匹配）") if geo.get("source") == "track" else ""))
    if g.is_video:
        from ..viewer import fmt_duration
        dur = fmt_duration(m.get("duration"))
        note = []
        if dur:
            note.append(_t('时长 {0}', dur))
        if dd.get("tz_from"):
            note.append(_t('时区按附近照片 {0} 推断', dd['tz_from']))
        elif dd.get("tz_guess"):
            note.append(_t("时区未知（按电脑时区显示）"))
        lines.append(_t("视频") + (_t("：") + _t("，").join(note) if note else "") + _t("（双击看画面，回车播放）"))
    cam = g.feat("camera", "model")
    if cam:
        lines.append(_t('相机：{0}', cam))
    if g.feat("camera", "lens"):
        lines.append(_t('镜头：{0}', g.feat('camera', 'lens')))
    exp = []
    if m.get("focal"):
        exp.append(f"{m['focal']:.0f}mm")
    if m.get("fnumber"):
        exp.append(f"f/{m['fnumber']:.1f}")
    if m.get("iso"):
        exp.append(f"ISO {m['iso']:.0f}")
    if exp:
        lines.append(_t("参数：") + "  ".join(exp))
    if settings is not None:
        c = classify_color(g.feats.get("color"), settings)
        if c:
            lines.append(_t('色调：{0} · {1} · 主色{2}', _t(c['warmth']), _t(c['tone']), _t(c['main'])))
    sc = g.feat("blur", "score")
    if sc is not None:
        lines.append(_t('清晰度分数：{0:.0f}', sc))
    rt = g.feats.get("rating") or {}
    marks = []
    if rt.get("rating"):
        marks.append("★" * int(rt["rating"]))
    if rt.get("label"):
        marks.append(_t('色标 {0}', LABEL_NAMES.get(rt['label'], rt['label'])))
    if rt.get("flag"):
        marks.append(FLAG_NAMES.get(rt["flag"], ""))
    if marks:
        lines.append(_t("标记：") + " · ".join(marks) + ("" if rt.get("manual") else _t("（照片 / .xmp 里原有）")))
    sim = g.feats.get("similar")
    if sim:
        lines.append(_t('相似照片：第 {0}/{1} 张', sim['rank'], sim['size']) + (_t("，这一组里最好") if sim.get("best") else ""))
        from ...ai.faceq import describe
        fq_text = describe(g)
        if fq_text:
            lines.append(_t("和同组其他几张比：{0}", fq_text))
    lines.append(_t("<span style='color:gray'>双击 / 空格看大图 · 1–5 打星 · P 留用 · X 弃用</span>"))
    return "<br>".join(lines)


class ThumbDelegate(QStyledItemDelegate):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.cell = QSize(168, 206)
        self.blur_threshold = 60.0
        self.show_score = False
        self.highlight_blurry = False
        self.show_similar = True

    def sizeHint(self, option, index):
        return self.cell

    def _paint_marks(self, qp: QPainter, img: QRect, rt: dict) -> None:
        """星级（左下）、留用 / 弃用（右上）、色标（左侧竖条）。"""
        p = theme.current()
        lab = rt.get("label")
        if lab:
            qp.fillRect(QRect(img.left(), img.top(), 4, img.height()), QColor(LABEL_COLORS.get(lab, "#888888")))
        stars = int(rt.get("rating") or 0)
        if stars > 0:
            qp.setFont(font("cn", 9, 700))
            txt = "★" * stars
            tw = QFontMetrics(qp.font()).horizontalAdvance(txt) + 10
            tr = QRect(img.left() + 6, img.bottom() - 20, tw, 17)
            qp.fillRect(tr, QColor(0, 0, 0, 170))
            qp.setPen(QColor(p.accent))
            qp.drawText(tr, Qt.AlignmentFlag.AlignCenter, txt)
        flag = rt.get("flag")
        if flag:
            txt = _t("留") if flag == "pick" else _t("弃")
            tr = QRect(img.right() - 22, img.top() + 4, 18, 18)
            qp.fillRect(tr, QColor(p.ok if flag == "pick" else p.danger))
            qp.setPen(QColor("#FFFFFF"))
            qp.setFont(font("cn", 8.5, 700))
            qp.drawText(tr, Qt.AlignmentFlag.AlignCenter, txt)

    def paint(self, qp: QPainter, option, index):
        p = theme.current()
        g = index.data(GroupRole)
        if g is None:
            return
        qp.save()
        qp.setRenderHint(QPainter.RenderHint.Antialiasing)
        qp.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = QRect(option.rect).adjusted(5, 5, -5, -5)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver)
        qp.fillRect(r, QColor(p.surface))
        img = QRect(r.left() + 6, r.top() + 6, r.width() - 12, r.width() - 12)
        qp.fillRect(img, QColor(p.surface2))
        pm = PIXMAPS.get(g.thumb, budget=True)
        if pm is not None:
            sc = SCALED.get(g.thumb, pm, img.size())
            x = img.left() + (img.width() - sc.width()) // 2
            y = img.top() + (img.height() - sc.height()) // 2
            qp.drawPixmap(x, y, sc)
        else:
            qp.setPen(QColor(p.ink3))
            qp.setFont(font("mono", 8))
            qp.drawText(img, Qt.AlignmentFlag.AlignCenter, "NO PREVIEW")
        # 标签
        tags = []
        over = index.data(LabelRole) or {}
        if over.get("tag"):
            tags.append((over["tag"], p.slab, p.slab_ink))
        elif g.kind not in ("jpeg",):
            tags.append((g.kind_label, p.slab, p.slab_ink))
        if g.date_is_guess:
            tags.append((_t("日期推测"), p.warn, "#FFFFFF"))
        elif g.date is None:
            tags.append((_t("无日期"), p.warn, "#FFFFFF"))
        if self.highlight_blurry and blur_state(g, self.blur_threshold) == "blurry":
            tags.append((_t("模糊"), p.danger, "#FFFFFF"))
        src = g.feat("geo", "source")
        if src == "inferred":
            tags.append((_t("地点推测"), p.accent2, "#FFFFFF"))
        elif src == "track":
            tags.append((_t("轨迹匹配"), p.ok, "#FFFFFF"))
        elif src == "manual":
            tags.append((_t("手动地点"), p.ink2, p.surface))
        if g.feat("date", "corrected"):
            tags.append((_t("时间校正"), p.accent, p.accent_ink))
        sim = g.feats.get("similar")
        if sim and self.show_similar:
            tags.append((_t('相似 {0}/{1}', sim['rank'], sim['size']), p.ink2, p.surface))
            if sim.get("best"):
                tags.append((_t("最佳"), p.ok, "#FFFFFF"))
            fq = g.feats.get("faceq") or {}
            if fq.get("closed"):
                tags.append((_t("闭眼 {0}", len(fq["closed"])), p.danger, "#FFFFFF"))
            if fq.get("bad"):
                tags.append((_t("表情 {0}", len(fq["bad"])), p.warn, "#FFFFFF"))
        rt = g.feats.get("rating") or {}
        if rt.get("flag") == "reject":
            veil = QColor(p.bg)
            veil.setAlpha(150)
            qp.fillRect(img, veil)
        ty = img.top() + 4
        qp.setFont(font("mono", 7.5, 600))
        fm = QFontMetrics(qp.font())
        for text, bg, fg in tags:
            tw = fm.horizontalAdvance(text) + 10
            tr = QRect(img.left() + 4, ty, tw, 16)
            qp.fillRect(tr, QColor(bg))
            qp.setPen(QColor(fg))
            qp.drawText(tr, Qt.AlignmentFlag.AlignCenter, text)
            ty += 19
        if g.is_video:
            from ..viewer import fmt_duration
            txt = "▶ " + (fmt_duration((g.meta or {}).get("duration")) or _t("视频"))
            qp.setFont(font("display", 9.5, 700))
            tw = QFontMetrics(qp.font()).horizontalAdvance(txt) + 14
            tr = QRect(img.right() - tw - 3, img.bottom() - 21, tw, 18)
            qp.fillRect(tr, QColor(0, 0, 0, 175))
            qp.setPen(QColor("#FFFFFF"))
            qp.drawText(tr, Qt.AlignmentFlag.AlignCenter, txt)
        if self.show_score and not g.is_video:
            sc = g.feat("blur", "score")
            st = blur_state(g, self.blur_threshold)
            txt = "—" if sc is None else f"{sc:.0f}"
            qp.setFont(font("display", 10, 700))
            tw = QFontMetrics(qp.font()).horizontalAdvance(txt) + 14
            tr = QRect(img.right() - tw - 3, img.bottom() - 21, tw, 18)
            qp.fillRect(tr, QColor(p.danger if st == "blurry" else (p.slab if st == "sharp" else p.ink3)))
            qp.setPen(QColor("#FFFFFF"))
            qp.drawText(tr, Qt.AlignmentFlag.AlignCenter, txt)
        self._paint_marks(qp, img, rt)
        # 文件名与日期
        ty = img.bottom() + 6
        qp.setFont(font("cn", 8.5, 500))
        qp.setPen(QColor(p.ink))
        name = QFontMetrics(qp.font()).elidedText(over.get("name") or g.name, Qt.TextElideMode.ElideMiddle,
                                                  r.width() - 14)
        qp.drawText(QRect(r.left() + 7, ty, r.width() - 14, 16), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, name)
        qp.setFont(font("mono", 7.5))
        qp.setPen(QColor(p.ink3))
        d = g.date
        ds = d.strftime("%Y-%m-%d %H:%M") if d else _t("日期未知")
        qp.drawText(QRect(r.left() + 7, ty + 16, r.width() - 14, 14), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, ds)
        # 边框
        if selected:
            qp.setPen(QPen(QColor(p.accent), 3))
            qp.drawRect(QRectF(r).adjusted(1.5, 1.5, -1.5, -1.5))
            qp.setPen(QPen(QColor(p.ink), 1))
            qp.drawRect(QRectF(r).adjusted(0, 0, -1, -1))
            tri = QPolygonF([QPointF(r.right() - 22, r.top()), QPointF(r.right() + 1, r.top()),
                             QPointF(r.right() + 1, r.top() + 23)])
            qp.setPen(Qt.PenStyle.NoPen)
            qp.setBrush(QColor(p.accent))
            qp.drawPolygon(tri)
            qp.setPen(QPen(QColor(p.accent_ink), 1.6))
            qp.drawLine(QPointF(r.right() - 11, r.top() + 6), QPointF(r.right() - 8, r.top() + 9))
            qp.drawLine(QPointF(r.right() - 8, r.top() + 9), QPointF(r.right() - 3, r.top() + 3))
        elif hover:
            qp.setPen(QPen(QColor(p.ink), 1))
            qp.drawRect(QRectF(r).adjusted(0, 0, -1, -1))
        else:
            qp.setPen(QPen(QColor(p.line), 1))
            qp.drawRect(QRectF(r).adjusted(0, 0, -1, -1))
        qp.restore()


class ThumbGrid(QListView):
    selection_changed = Signal(list)    # 选中的 gid 列表

    def __init__(self, parent=None, selectable: bool = True):
        super().__init__(parent)
        self.model_ = ThumbModel(self)
        self.delegate = ThumbDelegate(self)
        self.setModel(self.model_)
        self.setItemDelegate(self.delegate)
        self.setViewMode(QListView.ViewMode.IconMode)
        self.setFlow(QListView.Flow.LeftToRight)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setMovement(QListView.Movement.Static)
        self.setUniformItemSizes(True)
        self.setWrapping(True)
        self.setSpacing(0)
        self.setMouseTracking(True)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.verticalScrollBar().setSingleStep(24)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection if selectable
                              else QAbstractItemView.SelectionMode.SingleSelection)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self.doubleClicked.connect(self._open)
        self.selectionModel().selectionChanged.connect(self._sel_changed)
        self.settings_snapshot: dict | None = None
        HOOKS.repaint.connect(self.viewport().update)
        PIXMAPS.loaded.connect(self.viewport().update)

    def set_groups(self, groups: list, labels: dict | None = None) -> None:
        self.model_.set_groups(groups, labels)

    def set_cell_width(self, w: int) -> None:
        self.delegate.cell = QSize(w, w + 38)
        self.model_.layoutChanged.emit()

    def selected_gids(self) -> list[int]:
        return [self.model_.groups[i.row()].gid for i in self.selectionModel().selectedIndexes()]

    def select_gids(self, gids: set[int]) -> None:
        from PySide6.QtCore import QItemSelection, QItemSelectionModel
        sel = QItemSelection()
        for row, g in enumerate(self.model_.groups):
            if g.gid in gids:
                idx = self.model_.index(row)
                sel.select(idx, idx)
        self.selectionModel().select(sel, QItemSelectionModel.SelectionFlag.ClearAndSelect)

    def _sel_changed(self, *_):
        self.selection_changed.emit(self.selected_gids())

    def _group_at(self, pos: QPoint):
        idx = self.indexAt(pos)
        return idx.data(GroupRole) if idx.isValid() else None

    def _open(self, index):
        g = index.data(GroupRole)
        if not g:
            return
        if HOOKS.open is not None:
            HOOKS.open(self.model_.groups, index.row(), self)
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(g.primary))

    def keyPressEvent(self, e):
        k = e.key()
        cur = self.currentIndex()
        if k in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter) and cur.isValid():
            self._open(cur)
            return
        if HOOKS.rate is not None and not (e.modifiers() & (Qt.KeyboardModifier.ControlModifier
                                                             | Qt.KeyboardModifier.AltModifier)):
            from ..viewer import rating_change_for_key
            gids = self.selected_gids() or ([cur.data(GroupRole).gid] if cur.isValid() else [])
            if gids:
                first = next((g for g in self.model_.groups if g.gid == gids[0]), None)
                change = rating_change_for_key(k, first.feats.get("rating") if first else None)
                if change is not None:
                    HOOKS.rate(gids, change)
                    return
        super().keyPressEvent(e)

    def _menu(self, pos: QPoint):
        g = self._group_at(pos)
        if g is None:
            return
        m = QMenu(self)
        a1 = QAction(_t("打开图片"), m)
        a1.triggered.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(g.primary)))
        a2 = QAction(_t("在文件夹中显示"), m)
        a2.triggered.connect(lambda: reveal_in_explorer(g.primary))
        a3 = QAction(_t("复制文件路径"), m)
        a3.triggered.connect(lambda: QGuiApplication.clipboard().setText(g.primary))
        acts = [a1, a2, a3]
        if HOOKS.open is not None:
            a0 = QAction(_t("大图查看（空格）"), m)
            idx = self.indexAt(pos)
            a0.triggered.connect(lambda: self._open(idx))
            a1.setText(_t("用系统程序打开"))
            acts.insert(0, a0)
        if HOOKS.edit is not None and not g.is_video:
            ae = QAction(_t("修图（图层 / 调整 / 修复）…"), m)
            ae.triggered.connect(lambda: HOOKS.edit(g))
            acts.insert(1 if HOOKS.open is not None else 0, ae)
        if HOOKS.merge is not None:
            sel = [x for x in (self.model_.groups[i.row()] for i in self.selectionModel().selectedIndexes())
                   if not x.is_video]
            if len(sel) >= 2 and g in sel:
                am = QAction(_t("合并曝光（HDR，{0} 张）…", len(sel)), m)
                am.triggered.connect(lambda: HOOKS.merge(sel))
                acts.insert(2 if HOOKS.open is not None else 1, am)
        for a in acts:
            m.addAction(a)
        if HOOKS.rate is not None:
            gids = self.selected_gids() or [g.gid]
            m.addSeparator()
            sub = m.addMenu(_t('标记（{0} 张）', len(gids)))
            for text, change in ([(_t('{0}  {1} 星', '★' * n, n), {"rating": n}) for n in range(1, 6)]
                                 + [(_t("清除星级  0"), {"rating": 0}), (None, None),
                                    (_t("留用  P"), {"flag": "pick"}), (_t("弃用  X"), {"flag": "reject"}),
                                    (_t("取消留用 / 弃用  U"), {"flag": None}), (None, None)]
                                 + [(_t('色标：{0}', LABEL_NAMES[k]), {"label": k}) for k in ("Red", "Yellow", "Green", "Blue", "Purple")]
                                 + [(_t("清除色标"), {"label": None}), (None, None), (_t("清除本软件打的全部标记"), "clear")]):
                if text is None:
                    sub.addSeparator()
                    continue
                act = sub.addAction(text)
                act.triggered.connect(lambda _=False, c=change: HOOKS.rate(gids, None if c == "clear" else c))
        m.exec(self.viewport().mapToGlobal(pos))

    def viewportEvent(self, e):
        if e.type() == e.Type.ToolTip:
            g = self._group_at(e.pos())
            if g is not None:
                from PySide6.QtWidgets import QToolTip
                QToolTip.showText(e.globalPos(), tooltip_for(g, self.settings_snapshot), self)
                return True
        return super().viewportEvent(e)


def reveal_in_explorer(path: str) -> None:
    try:
        if sys.platform.startswith("win"):
            subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", path])
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))
    except Exception:
        QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))


def open_folder(path: str) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(path))
