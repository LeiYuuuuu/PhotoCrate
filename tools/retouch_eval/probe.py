"""把一组调整参数渲染到固定的色卡上，量出它实际造成了什么变化。

不直接比滑块：“提亮”可以用曝光、阴影、色阶任意一种做，只要结果变亮就算对。颜色在 Lab 里量（D65，L 0–100）。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from photocrate.edit import adjust  # noqa: E402

CELL = 120
GRAYS = [8, 30, 60, 95, 128, 165, 200, 235, 250]                       # sRGB 灰
COLORS = {"skin1": (224, 172, 140), "skin2": (198, 140, 108), "sky": (120, 165, 215), "sky2": (90, 140, 200),
          "leaf": (86, 125, 60), "grass": (120, 150, 70), "red": (190, 60, 55), "orange": (225, 140, 60),
          "yellow": (225, 200, 80)}


def lab(rgb) -> np.ndarray:
    x = np.asarray(rgb, np.float64)
    x = np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)
    m = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]])
    t = x @ m.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(t > 0.008856, np.cbrt(t), 7.787 * t + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


NAMES = [f"g{g}" for g in GRAYS] + list(COLORS)


def _chart() -> np.ndarray:
    vals = [(g, g, g) for g in GRAYS] + list(COLORS.values())
    img = np.zeros((2 * CELL, 9 * CELL, 3), np.float32)
    for i, v in enumerate(vals):
        r, c = divmod(i, 9)
        img[r * CELL:(r + 1) * CELL, c * CELL:(c + 1) * CELL] = np.array(v, np.float32) / 255
    return img


CHART = _chart()


def _read(img) -> dict[str, np.ndarray]:
    out = {}
    m = CELL // 3
    for i, n in enumerate(NAMES):
        r, c = divmod(i, 9)
        patch = img[r * CELL + m:(r + 1) * CELL - m, c * CELL + m:(c + 1) * CELL - m]
        out[n] = lab(patch.reshape(-1, 3).mean(0))
    return out


def _render(flat: dict) -> dict[str, np.ndarray]:
    return _read(adjust.develop(CHART, flat, adjust.RenderCtx(1.0, CHART.shape[1], CHART.shape[0])))


BASE = _render(adjust.default_params())


def _chroma(v) -> float:
    """相对彩度 C / L：只提亮不加饱和时不变，不会把“变亮”误算成“变艳”。"""
    return float(np.hypot(v[1], v[2]) / max(v[0], 1.0))


def _hue(v) -> float:
    return float(np.degrees(np.arctan2(v[2], v[1])))


def measure(params: dict) -> dict[str, float]:
    """参数 → 变化量。暗角、颗粒、锐化、降噪这些和色卡无关的滑块直接读数值。"""
    p = adjust.normalize(params)
    flat = dict(p)
    for k in ("vignette", "grain", "denoise", "sharpen"):
        flat[k] = 0.0
    r = _render(flat)
    d = {n: r[n] - BASE[n] for n in NAMES}
    mid = ["g60", "g95", "g128", "g165", "g200"]
    cols = list(COLORS)

    def avg(ns, k):
        return float(np.mean([d[n][k] for n in ns]))

    def rel(ns):
        a, b = (np.mean([_chroma(x[n]) for n in ns]) for x in (BASE, r))
        return float((b / a - 1) * 100)

    return {
        "bright": avg(mid, 0),
        # 明暗比的变化（百分比）：整体提亮时不变，只有反差真的变了才动
        "contrast": float(100 * np.log((max(r["g200"][0], 0.1) / max(r["g60"][0], 1)) / (BASE["g200"][0] / BASE["g60"][0]))),
        "hi": avg(["g200", "g235", "g250"], 0), "sh": avg(["g30", "g60"], 0), "black": float(d["g8"][0]),
        "warm": avg(mid, 2), "tint": avg(mid, 1),
        "hi_warm": avg(["g200", "g235"], 2), "sh_warm": avg(["g30", "g60"], 2), "sh_tint": avg(["g30", "g60"], 1),
        "sat": rel(cols),
        "skin_L": avg(["skin1", "skin2"], 0), "skin_b": avg(["skin1", "skin2"], 2), "skin_a": avg(["skin1", "skin2"], 1),
        "skin_C": rel(["skin1", "skin2"]),
        "sky_C": rel(["sky", "sky2"]), "sky_L": avg(["sky", "sky2"], 0), "sky_b": avg(["sky", "sky2"], 2),
        "green_C": rel(["leaf", "grass"]), "green_L": avg(["leaf", "grass"], 0),
        "green_hue": float(np.mean([_hue(r[n]) - _hue(BASE[n]) for n in ("leaf", "grass")])),
        "clarity": float(p["clarity"]), "detail": float(p["clarity"]) + float(p["sharpen"]), "sharpen": float(p["sharpen"]),
        "denoise": float(p["denoise"]), "grain": float(p["grain"]), "vignette": float(p["vignette"]),
    }


# 多大的变化才算“看得出来”：约为词典里“轻一点”幅度（0.6 倍：曝光 0.27、色温 13、色调 8、饱和度 -15…）效果的六成
THR = {"bright": 2.0, "contrast": 2.5, "hi": 0.5, "sh": 1.2, "black": 0.4, "warm": 0.8, "tint": 0.4, "hi_warm": 1.2,
       "sh_warm": 0.8, "sh_tint": 0.5, "sat": 2.5, "skin_L": 1.0, "skin_b": 1.0, "skin_a": 0.5, "skin_C": 2.5, "sky_C": 3.0,
       "sky_L": 1.5, "sky_b": 2.0, "green_C": 3.0, "green_L": 1.5, "green_hue": 3.0, "clarity": 5.0, "detail": 8.0,
       "sharpen": 5.0, "denoise": 8.0, "grain": 6.0, "vignette": 5.0}


def sane(m: dict) -> bool:
    """没有把照片弄坏：亮度没跑飞、灰阶没压平、颜色没溢出。"""
    return abs(m["bright"]) < 26 and m["contrast"] > -70 and m["sat"] < 80 and abs(m["warm"]) < 32 and abs(m["tint"]) < 25


def moved(m: dict) -> bool:
    """至少有一项变化清楚可见（几乎不动的参数不能算做到了）。"""
    return any(abs(v) > 1.5 * THR[k] for k, v in m.items())


_RANGE = re.compile(r"(\w+)\[(-?[\d.]+),(-?[\d.]+)\]$")


def check(token: str, m: dict) -> bool:
    """bright+ 变亮 / bright- 变暗 / bright++ 明显变亮 / bright~ 基本不变 / bright>= 没有变暗 / bright<= 没有变亮 /
    bright[1,8] 在范围内；a+|b- 任一满足。"""
    if "|" in token:
        return any(check(t, m) for t in token.split("|"))
    r = _RANGE.match(token)
    if r:
        return float(r[2]) <= m[r[1]] <= float(r[3])
    for op in ("++", "--", ">=", "<=", "+", "-", "~"):
        if token.endswith(op):
            k = token[: -len(op)]
            v, t = m[k], THR[k]
            return {"++": v > 3 * t, "--": v < -3 * t, ">=": v > -t, "<=": v < t, "+": v > t, "-": v < -t,
                    "~": abs(v) < 1.5 * t}[op]
    raise ValueError(token)
