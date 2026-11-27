"""生成训练数据（第三版）：标签由程序按影匣的调色词典算出来，说法由本机的开源模型（Apache 2.0）来写。

和第一版的区别（第一版 1.4 万条没有比 2000 条更好）：
- 先让老师只写“一件事”的说法，从一串容易混的选项里认出是哪件事才算数；多要求的句子由核对过的说法拼起来，一项都不会漏。
- 每条标签都渲染到色卡上量一遍（probe）：方向反了、漏了一项、动了“别动”的，要么自动补偿，要么丢掉。
- 意境不再让老师打分（它几乎每个都加颗粒和暗角），改成直接给三次参数取一致的，再用选择题把方向打架的去掉。
- 加入：风格 / 意境 + 例外（“胶片感，但不要颗粒”）、分离色调、黑白、单个颜色、直接报数值、修复题。

第三版补抱怨类：第二版的抱怨又少又不均（“整张太亮”只剩 3 句），因为核对时近义的毛病互相打架、字面限制又逼老师跑题。
- 抱怨单独造：毛病 × 具体东西 / 场景 × 五种说法，核对时近义的毛病也算认出；
- 意境去掉只靠选择题补出来的套话（1691 条里有 464 条是同一个“色温 -14”），同一种参数组合限量；
- “风格，但别……”只留真的改变了参数的，“别……”的说法也由老师写；加短语式说法（“压高光”这种）；
- “帮我修好”一类不再让模型猜数值，留空交给 engine.diagnose（规则版 +15%，模型两个种子 +5% / -13%）。

第四版（第三轮评分后看了 heldout2 的错题，按错的“种类”补，不照着题写；heldout2 从此只当开发集，新留出题是 heldout3）：
- 抱怨再补一轮“现象 / 比方”说法：逆光脸黑、闪光脸白、白东西没了层次、暗光噪点、描边亮线、磨皮像塑料、四角发黑、灰雾、褪色；
- 程度：“拉满 / 拉到爆 / 往死里”这类极重说法单独造，而且不按照片现状收放，幅度保留；
- 亮部、暗部分别染不同颜色（以前几乎只学到“亮暖暗冷”一种）；“不要带紫色”这类去偏色的说法；
- 局部补“只留一种颜色其余黑白”“腮红口红”；每个意境多用一句说法。

第五版（heldout3 只看了分类分数：复合、否定、风格最弱；按开发集里这三类错题的“种类”补，heldout3 仍封存，新留出题是 heldout4）：
- 否定：新增“别变暗 / 颜色别变淡 / 别发软”三种提醒；意境 + 例外从“随机挑一个、多半没影响就扔掉”改成挑真的会改变参数的（第四版只剩 52 条）；
- 复合：拼接多到 4 件事，加不带标点的连写（“压高光提阴影”）；意境 + 再加一件事；风格 + 一件事放宽限量；
- 风格：让老师列一批有名字的风格 / 色调（XX 风、XX 感、年代、胶卷、画风……），和意境一样投票定参数。
  以前不认识的风格名，模型多半给同一组“偏暗偏冷加对比”。

不用 Claude / GPT / Gemini 的输出；不含测评题（开发集和留出集都比对，意境题连核心词都不许出现）。
可中断续跑：各阶段结果追加在 userdata/retouch_train/data5/（1–20 步从 data4 复制）。

  gen_data.py [分钟数]
"""
from __future__ import annotations

import json
import random
import re
import sys
import time
import urllib.request
import zlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]
import items as items_mod  # noqa: E402
import probe  # noqa: E402
from photocrate.assist import effects, engine, llm  # noqa: E402
from photocrate.assist.features import FEATURES  # noqa: E402
from photocrate.assist.photo import PhotoStats, analyze  # noqa: E402
from photocrate.assist.text import normalize, similarity  # noqa: E402
from photocrate.edit import adjust  # noqa: E402

OUT = ROOT / "userdata" / "retouch_train" / "data5"
OLD = ROOT / "userdata" / "retouch_train" / "data"
BASE, MODEL = "http://127.0.0.1:1234/v1", "qwen3.5-4b"
WORKERS = 4
SCALE = {"轻": 0.6, "中": 1.0, "重": 1.5, "极": 2.2}


def chat(prompt, schema, temp=0.8, max_tokens=700, tries=3):
    body = {"model": MODEL, "messages": [{"role": "user", "content": prompt}], "temperature": temp, "max_tokens": max_tokens,
            "response_format": {"type": "json_schema", "json_schema": {"name": "out", "schema": schema, "strict": True}},
            "chat_template_kwargs": {"enable_thinking": False}, "reasoning_effort": "none"}
    for i in range(tries):
        try:
            req = urllib.request.Request(BASE + "/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=180) as r:
                msg = json.load(r)["choices"][0]["message"]
            t = msg.get("content") or msg.get("reasoning_content") or ""     # LM Studio 把会思考的模型的 JSON 放在后者
            t = t.split("</think>")[-1]
            return json.loads(t[t.index("{"):t.rindex("}") + 1])
        except Exception:
            time.sleep(1 + i)
    return None


def pmap(fn, jobs, path: Path, deadline: float):
    """逐条落盘；已有的跳过；到点就停（保证后面的训练有时间）。"""
    done = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            done[r["id"]] = r
    todo = [j for j in jobs if j["id"] not in done]
    t0 = time.time()
    with path.open("a", encoding="utf-8") as fh, ThreadPoolExecutor(WORKERS) as ex:
        for k in range(0, len(todo), 64):
            if time.time() > deadline:
                print("到点停止", path.name, k, "/", len(todo), flush=True)
                break
            for j, r in zip(todo[k:k + 64], ex.map(fn, todo[k:k + 64])):
                if r is not None:
                    rec = {**j, **r}
                    done[j["id"]] = rec
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fh.flush()
    print(path.name, len(done), "条", f"{time.time() - t0:.0f}s", flush=True)
    ids = {j["id"] for j in jobs}
    return [r for r in done.values() if r["id"] in ids]


def arr(lo, hi):
    return {"type": "object", "properties": {"s": {"type": "array", "items": {"type": "string"}, "minItems": lo, "maxItems": hi}},
            "required": ["s"], "additionalProperties": False}


def clean(r, lo, hi):
    return {"s": [x.strip().strip("。！!") for x in r.get("s", []) if isinstance(x, str) and lo <= len(x.strip()) <= hi]} if r else None


def pick_schema(letters):
    return {"type": "object", "properties": {"c": {"type": "string", "enum": list(letters)}}, "required": ["c"], "additionalProperties": False}


# ---------------------------------------------------------------------------
# 防止和测评题撞车
# ---------------------------------------------------------------------------
EVAL = [(c, normalize(q)) for w in ("dev", "heldout", "heldout2", "heldout3", "heldout4") for c, q, _ in items_mod.load(w)]
_COMMON = ("的感觉", "的氛围", "的气氛", "的意境", "的样子", "一点", "看起来", "想要", "像", "不要", "照片", "画面", "颜色", "整体", "稍微", "那种",
           "氛围", "一样", "风格", "色调", "感觉", "看着", "有点", "很", "的", "了", "那么重", "最后", "时候", "得")


def _cores():
    out = set()
    for c, e in EVAL:
        if c == "意境":
            s = e
            for w in _COMMON:
                s = s.replace(w, " ")
            for seg in s.split():
                if len(seg) >= 2:
                    out.add(seg if len(seg) <= 3 else "")
                    out.update(seg[i:i + 3] for i in range(len(seg) - 2))
    return out - {""}


CORES = _cores()


def leaks(q: str, mood: bool) -> bool:
    n = normalize(q)
    if mood and any(x in n for x in CORES):
        return True
    for c, e in EVAL:
        if n == e or similarity(n, e) > (0.6 if mood else 0.72):
            return True
        if mood and c == "风格":
            s = e
            for w in _COMMON:
                s = s.replace(w, " ")
            if any(" " not in s[i:i + 3] and s[i:i + 3] in n for i in range(len(s) - 2)):
                return True
    return False


# ---------------------------------------------------------------------------
# 一件事：词典里的轴 + 几样词典没有的（分离色调、黑白、单个颜色）
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Move:
    id: str
    up_name: str
    down_name: str
    up: dict
    down: dict
    why_up: str
    why_down: str
    tok_up: str                  # 色卡上应该看到的变化
    tok_down: str
    must: str = ""               # 说法里必须出现的字（区分“绿植”和“整体偏绿”这类）
    ban: str = ""
    axis: object = None


_TOK = {"bright": ("bright+", "bright-"), "contrast": ("contrast+", "contrast-"), "highlights": ("hi-", "hi+"), "shadows": ("sh+", "sh-"),
        "warm": ("warm+", "warm-"), "tint": ("tint+", "tint-"), "sat": ("sat+", "sat-"), "clarity": ("detail+", "detail-"),
        "clear": ("contrast+|black-", "contrast-|black+"), "fade": ("black+", "black-"), "vignette": ("vignette-", "vignette+"),
        "grain": ("grain+", "denoise+"), "noise": ("denoise+", "grain+"), "sky": ("sky_C+", "sky_C-"), "green": ("green_C+", "green_C-"),
        "skin": ("skin_L+", "skin_L-"), "skin_yellow": ("skin_b-", "skin_b+"), "rosy": ("skin_a+", "skin_a-")}
_SKINW = "皮肤|肤色|脸|面色|气色|人物|美白|白皙|红润|血色|小麦|古铜"
_NAT = "草|树|叶|植|绿色|绿植|森林|山|花园|公园"
_MUST = {"sky": ("天|云|海|湖|水", ""), "green": (_NAT, ""), "skin": (_SKINW, "黄|红"), "skin_yellow": (_SKINW + "|黄", ""), "rosy": (_SKINW, ""),
         "tint": ("绿|洋红|品红|粉|紫|青", _NAT + "|天|" + _SKINW), "warm": ("", _SKINW + "|天空|草|树|高光|亮部|阴影|暗部"),
         "bright": ("", "高光|亮部|亮处|阴影|暗部|暗处|暗的地方|天|脸|皮肤|四周|角"), "highlights": ("高光|亮部|亮处|天|白|曝|亮的地方|窗|最亮", ""),
         "shadows": ("阴影|暗|黑", "四周|角|边"), "vignette": ("暗角|四周|边|角|中间", ""), "grain": ("颗粒|噪|胶片|杂点|颗", ""),
         "noise": ("噪|杂点|颗粒|脏点|干净|麻点|杂色", ""), "sat": ("", "天|草|树|" + _SKINW)}
MOVES: dict[str, Move] = {}
for _a in effects.AXES:
    _must, _ban = _MUST.get(_a.id, ("", ""))
    _r = (lambda s: s.replace("人物|", ""))
    MOVES[_a.id] = Move(_a.id, _a.up_name, _a.down_name, dict(_a.up), dict(_a.down), _a.why_up, _a.why_down, *_TOK[_a.id],
                        _r(_must), _r(_ban), _a)
# 词典里噪点的“加”和颗粒重复，哑光 / 黑位实和通透重叠，都只留一边
_SKIP = {("noise", -1), ("grain", -1)}


def _mv(id, un, dn, up, down, wu, wd, tu, td, must="", ban=""):
    MOVES[id] = Move(id, un, dn, up, down, wu, wd, tu, td, must, ban)


_mv("hi_tone", "高光染暖", "高光染冷", {"sp_hi_hue": 35, "sp_hi_sat": 24}, {"sp_hi_hue": 210, "sp_hi_sat": 22}, "只给亮部染一点橙黄", "只给亮部染一点蓝青",
    "hi_warm+", "hi_warm-", "高光|亮部|亮处|亮的地方|最亮", "阴影|暗")
_mv("sh_tone", "阴影染暖", "阴影染冷", {"sp_sh_hue": 35, "sp_sh_sat": 30}, {"sp_sh_hue": 205, "sp_sh_sat": 28}, "只给暗部染一点橙黄", "只给暗部染一点蓝青",
    "sh_warm+", "sh_warm-", "阴影|暗", "高光|亮部|亮处")
_mv("mono", "变成黑白", "", {"saturation": -100, "contrast": 8}, {}, "去掉所有颜色", "", "sat--", "", "黑白|单色|灰度|没有颜色|去色|去掉颜色|无色")
_mv("red", "红色更浓", "红色更淡", {"hsl:red": (0, 28, -5)}, {"hsl:red": (0, -32, 5)}, "只动画面里红色的东西", "只动画面里红色的东西", "", "", "红", "脸|皮肤|肤")
_mv("yellow", "黄色更浓", "黄色更淡", {"hsl:yellow": (0, 28, 0)}, {"hsl:yellow": (0, -35, 5)}, "只动画面里黄色的东西", "只动画面里黄色的东西", "", "", "黄色|黄的",
    "脸|皮肤|肤|整体|色温")
_mv("green_lum", "绿色更亮", "绿色更暗", {"hsl:green": (0, 0, 28), "hsl:yellow": (0, 0, 10)}, {"hsl:green": (0, 0, -30), "hsl:yellow": (0, 0, -10)},
    "草、树叶这类绿色变亮", "草、树叶这类绿色变暗、变沉", "green_L+", "green_L-", "草|树|叶|植|绿")

CONF = {"bright": ["shadows", "highlights", "contrast"], "shadows": ["bright", "highlights", "vignette"], "highlights": ["bright", "shadows", "contrast"],
        "warm": ["skin_yellow", "tint", "hi_tone"], "tint": ["green", "rosy", "warm"], "green": ["tint", "green_lum", "sat"],
        "green_lum": ["green", "bright", "shadows"], "sat": ["clear", "contrast", "warm"], "clarity": ["clear", "noise", "contrast"],
        "clear": ["contrast", "clarity", "fade"], "contrast": ["bright", "clear", "shadows"], "fade": ["clear", "bright", "sat"],
        "vignette": ["bright", "shadows", "contrast"], "grain": ["noise", "clarity", "fade"], "noise": ["grain", "clarity", "bright"],
        "sky": ["warm", "highlights", "sat"], "skin": ["bright", "skin_yellow", "rosy"], "skin_yellow": ["warm", "skin", "rosy"],
        "rosy": ["skin_yellow", "skin", "red"], "hi_tone": ["warm", "sh_tone", "highlights"], "sh_tone": ["warm", "hi_tone", "shadows"],
        "mono": ["sat", "fade", "contrast"], "red": ["sat", "rosy", "warm"], "yellow": ["warm", "skin_yellow", "sat"]}
_BAD = {frozenset(x) for x in (
    ("bright", "shadows"), ("warm", "skin_yellow"), ("noise", "grain"), ("clarity", "clear"), ("skin", "skin_yellow"), ("skin", "rosy"),
    ("fade", "contrast"), ("clear", "contrast"), ("clear", "fade"), ("skin_yellow", "rosy"), ("bright", "highlights"), ("green", "green_lum"),
    ("warm", "hi_tone"), ("warm", "sh_tone"), ("red", "rosy"), ("yellow", "skin_yellow"), ("yellow", "warm"), ("sat", "sky"), ("sat", "green"),
    ("sat", "red"), ("sat", "yellow"), ("tint", "green"), ("tint", "rosy"), ("warm", "sky"), ("mono", "sat"), ("mono", "warm"), ("mono", "tint"),
    ("mono", "sky"), ("mono", "green"), ("mono", "skin"), ("mono", "skin_yellow"), ("mono", "rosy"), ("mono", "red"), ("mono", "yellow"),
    ("mono", "green_lum"), ("mono", "hi_tone"), ("mono", "sh_tone"), ("sat", "skin"), ("sat", "rosy"), ("sat", "skin_yellow"), ("shadows", "fade"),
    ("highlights", "hi_tone"), ("warm", "rosy"), ("shadows", "skin"), ("bright", "skin"), ("clear", "shadows"), ("contrast", "shadows"),
    ("vignette", "bright"))}


def nm(m):
    a = MOVES[m["a"]]
    return a.up_name if m["s"] > 0 else a.down_name


def why(m):
    a = MOVES[m["a"]]
    return a.why_up if m["s"] > 0 else a.why_down


# ---------------------------------------------------------------------------
# 标签：参数 → 色卡核对 → 补偿
# ---------------------------------------------------------------------------
KEEP = {  # 说明文字、检查项、和哪些事冲突
    "sat~": ("颜色浓淡不变", "sat[-5,5]", {"sat", "mono", "clear"}), "sat<": ("颜色不更艳", "sat<=", {"sat"}), "warm~": ("冷暖不变", "warm~", {"warm"}),
    "warm<": ("不偏黄", "warm<=", {"warm"}), "warm>": ("不偏蓝", "warm>=", {"warm"}), "hi<": ("高光不过曝", "hi[-40,3]", {"highlights"}),
    "sh>": ("暗部不死黑", "sh[-6,60]", {"shadows"}), "bright<": ("不变亮", "bright<=", {"bright", "highlights", "shadows", "skin", "clear"}),
    "bright~": ("亮度不变", "bright~", {"bright", "shadows", "highlights", "clear", "fade"}), "skin~": ("肤色不变", "skin_C[-6,6]", {"skin", "skin_yellow", "rosy", "warm", "tint", "mono"}),
    "skin_b>": ("肤色保持暖", "skin_b>=", {"skin", "skin_yellow", "rosy"}), "tint>": ("不偏绿", "sh_tint>=", {"tint", "sh_tone"}), "tint<": ("不偏紫不偏粉", "tint<=", {"tint"}), "contrast<": ("对比不更强", "contrast<=", {"contrast", "clear", "fade"}),
    "vignette": ("不加暗角", "vignette>=", {"vignette"}), "grain": ("不加颗粒", "grain<=", {"grain", "noise"}), "fade": ("不发灰", "black<=", {"fade", "shadows", "clear"}),
    "bright>": ("不变暗", "bright>=", {"bright", "shadows", "highlights", "vignette"}), "sat>": ("颜色不变淡", "sat>=", {"sat", "mono", "fade"}),
    "contrast>": ("不发软、不变平", "contrast>=", {"contrast", "fade", "clear"})}
KEEP_TEXT = {
    "sat~": ["颜色别动", "饱和度不变", "别动饱和度", "颜色浓淡保持原样", "颜色不要变"], "sat<": ["颜色别更艳", "别太艳", "颜色不要变浓", "饱和度别上去", "别弄得太鲜艳"],
    "warm~": ["冷暖别动", "色温不变", "色温保持原样", "别改色温", "不要动冷暖"], "warm<": ["别偏黄", "不要发黄", "别弄得黄黄的", "不要太暖"],
    "warm>": ["别偏蓝", "不要发蓝", "别弄得太冷", "不要偏冷"], "hi<": ["高光别爆", "亮部别过曝", "别过曝", "高光别溢出", "白的地方别丢细节", "天空别曝掉"],
    "sh>": ["暗部别死黑", "阴影里的细节留着", "黑的地方别糊成一团", "暗部细节别丢"], "bright<": ["别变亮", "不要更亮", "亮度别上去"],
    "bright~": ["亮度不变", "亮度别动", "明暗保持原样"], "skin~": ["肤色别动", "皮肤别变", "人的肤色保持原样", "别影响肤色"],
    "tint>": ["别偏绿", "不要发绿", "别弄得绿绿的"], "tint<": ["别偏紫", "不要发粉", "别偏洋红"],
    "skin_b>": ["肤色还是要暖的", "皮肤别跟着变冷", "人脸别发青"], "contrast<": ["对比别更强", "反差别变大", "别太硬"],
    "vignette": ["不要暗角", "四周别压暗", "别加暗角"], "grain": ["不要颗粒", "别加颗粒", "颗粒就不要了"], "fade": ["别发灰", "黑的地方别发灰", "不要褪色"],
    "bright>": ["别太暗", "别变暗", "亮度别往下掉", "别弄得黑乎乎的"], "sat>": ["颜色别变淡", "别把颜色弄没了", "颜色别褪", "别太素"],
    "contrast>": ["别发软", "别变平", "层次别丢", "别弄得灰蒙蒙软塌塌"]}


def to_items(d):
    out = []
    for k in sorted(d, key=lambda k: (k.startswith("hsl:"), list(adjust.SLIDERS).index(k) if k in adjust.SLIDERS else 0, k)):
        v = d[k]
        if k.startswith("hsl:"):
            for part, x in zip(("hue", "sat", "lum"), v):
                if round(x):
                    out.append({"key": f"{k}:{part}", "value": int(max(-100, min(100, round(x)))), "why": ""})
        else:
            _n, lo, hi, nd = adjust.SLIDERS[k]
            x = round(max(lo, min(hi, v)), nd)
            x = x if nd else int(x)
            if x:
                out.append({"key": k, "value": x, "why": ""})
    return out


def to_params(d):
    p = adjust.default_params()
    for k, v in d.items():
        if k.startswith("hsl:"):
            p["hsl"][k[4:]] = [float(max(-100, min(100, x))) for x in v]
        else:
            _n, lo, hi, _nd = adjust.SLIDERS[k]
            p[k] = float(max(lo, min(hi, v)))
    return p


def add(d, e, sc=1.0):
    for k, v in e.items():
        if isinstance(v, tuple):
            d[k] = tuple(x + y * sc for x, y in zip(d.get(k, (0, 0, 0)), v))
        elif k.endswith("_hue"):
            d[k] = v
        else:
            d[k] = d.get(k, 0) + v * sc
    return d


_FIX = {  # 检查项的量偏高 / 偏低时补什么
    "sat": ({"saturation": -4}, {"saturation": 4}), "warm": ({"temp": -4}, {"temp": 4}), "hi": ({"highlights": -10, "whites": -4}, {"highlights": 10}),
    "sh": ({"shadows": -6}, {"shadows": 8, "blacks": 4}), "bright": ({"exposure": -0.06}, {"exposure": 0.06}), "contrast": ({"contrast": -4}, {"contrast": 4}),
    "skin_C": ({"hsl:orange": (0, -5, 0), "hsl:red": (0, -3, 0)}, {"hsl:orange": (0, 5, 0), "hsl:red": (0, 3, 0)}),
    "skin_b": ({"hsl:orange": (0, -6, 0)}, {"hsl:orange": (2, 8, 0)}), "sh_tint": ({"tint": -2}, {"tint": 2, "sp_sh_sat": -3}), "tint": ({"tint": -2}, {"tint": 2}),
    "vignette": ({}, {"vignette": 10}), "grain": ({"grain": -100}, {}), "black": ({"fade": -8, "blacks": -6}, {"blacks": 6, "fade": 4})}


def fit(d, keeps, toks=()):
    """按 keeps 补偿，再核对全部检查项。通不过返回 None。"""
    want = [KEEP[k][1] for k in keeps]
    d = dict(d)
    for _ in range(25):
        m = probe.measure(to_params(d))
        bad = [t for t in want if not probe.check(t, m)]
        if not bad:
            break
        t = bad[0]
        k = re.match(r"[a-zA-Z_]+", t)[0]
        r = re.match(r"\w+\[(-?[\d.]+),(-?[\d.]+)\]", t)
        hi = m[k] > float(r[2]) if r else (m[k] > 0)
        e = _FIX[k][0 if hi else 1]
        if not e:
            return None
        add(d, e)
        for x in ("grain", "fade", "sp_sh_sat", "sp_hi_sat"):
            if x in d:
                d[x] = max(0, d[x])
    m = probe.measure(to_params(d))
    if not all(probe.check(t, m) for t in [*want, *toks]) or not probe.sane(m) or not probe.moved(m):
        return None
    return d


def move_params(mv, st=None):
    d = {}
    for m in mv:
        a = MOVES[m["a"]]
        mult, extra = 1.0, {}
        if a.axis is not None:
            mult, extra, _ = engine._adapt(a.axis, m["s"], st)
        add(d, a.up if m["s"] > 0 else a.down, SCALE[m["lv"]] * mult if m["a"] != "mono" else 1.0)
        for k, v in extra.items():
            d[k] = max(d.get(k, 0), v) if k.startswith("lv_") else d.get(k, 0) + v
    return d


def toks(mv):
    out = []
    for m in mv:
        a = MOVES[m["a"]]
        t = a.tok_up if m["s"] > 0 else a.tok_down
        if t:
            out.append(t)
    return out


# ---------------------------------------------------------------------------
# 说法
# ---------------------------------------------------------------------------
# 想要 (事, 方向) 的人，嫌照片现在是什么样。老师写抱怨、核对抱怨都只看这个“毛病”，反过来由程序做（4B 自己反会反错）
STATE = {("bright", 1): "整张太暗", ("bright", -1): "整张太亮", ("contrast", 1): "反差太小、太平、没层次", ("contrast", -1): "反差太大、太硬",
         ("highlights", 1): "亮的地方太亮、过曝", ("highlights", -1): "亮部不够亮、高光发闷", ("shadows", 1): "暗部死黑、看不清", ("shadows", -1): "暗部太亮、不够沉",
         ("warm", 1): "整张太冷、发蓝", ("warm", -1): "整张太暖、发黄", ("tint", 1): "整张发绿", ("tint", -1): "整张发紫、发粉",
         ("sat", 1): "颜色太淡、寡淡", ("sat", -1): "颜色太艳、太浓", ("clarity", 1): "糊、不清晰、软绵绵", ("clarity", -1): "太锐、太生硬",
         ("clear", 1): "灰蒙蒙、像蒙了一层雾", ("clear", -1): "太干净太实，缺少朦胧感", ("fade", 1): "黑得太实，缺少哑光褪色感", ("fade", -1): "黑色发灰、不够黑",
         ("vignette", 1): "四周太亮、视线不集中", ("vignette", -1): "四周太暗、四个角发黑", ("grain", 1): "太光滑太数码，没有颗粒", ("noise", 1): "噪点、杂点太多",
         ("sky", 1): "天空太淡、不够蓝", ("sky", -1): "天空蓝得太过、太假", ("green", 1): "草和树不够绿", ("green", -1): "草和树绿得太艳、太假",
         ("skin", 1): "皮肤太黑、太暗沉", ("skin", -1): "皮肤太白、不够健康", ("skin_yellow", 1): "皮肤、脸发黄", ("skin_yellow", -1): "皮肤发青、不够暖",
         ("rosy", 1): "脸没血色、苍白", ("rosy", -1): "脸、皮肤发红", ("hi_tone", 1): "高光太冷", ("hi_tone", -1): "高光太暖太黄", ("sh_tone", 1): "阴影太冷",
         ("sh_tone", -1): "阴影太暖太黄", ("red", 1): "红色不够红", ("red", -1): "红色太艳", ("yellow", 1): "黄色不够黄", ("yellow", -1): "黄色太艳",
         ("green_lum", 1): "草、树的绿色太暗", ("green_lum", -1): "草、树的绿色太亮", ("mono", 1): "有颜色"}
FORM = {"想要": "直接说想要的效果（不要抱怨）", "抱怨": "只抱怨这个毛病，不说想要什么",
        "否定": "用“不要这么 / 别那么 / 不想要 / 别这么”加上这个毛病来说", "比喻": "抱怨这个毛病，并打一个生活里的比方来形容它"}
LVTEXT = {"轻": "程度轻，用“稍微、一点点、略微、一丢丢”这类词", "中": "不加程度词", "重": "程度重，用“很、明显、多一些、好多”这类词",
          "极": "程度极重，用“非常非常、拉满、狠狠、夸张地、超级”这类词"}


def single_jobs():
    for a in MOVES.values():
        for s in (1, -1):
            if (a.id, s) in _SKIP or not (a.up if s > 0 else a.down):
                continue
            for form in FORM:
                if a.id == "mono" and form != "想要":
                    continue
                for lv in (("轻", "中", "重", "极") if form == "想要" else ("中", "重")):
                    if a.id in ("mono", "hi_tone", "sh_tone") and lv in ("重", "极"):
                        continue
                    for b in range(2 if form in ("想要", "抱怨") and lv == "中" else 1):
                        yield {"id": f"{a.id}{s}{form}{lv}{b}", "m": {"a": a.id, "s": s, "lv": lv, "form": form}}


def write_single(j):
    m = j["m"]
    a = MOVES[m["a"]]
    aim = f"用户想达到的效果：{nm(m)}（{why(m)}）" if m["form"] == "想要" else f"照片现在的毛病：{STATE[m['a'], m['s']]}"
    p = (f"你在模拟普通人对修图软件说的话。写 8 句不同的中文口语。\n{aim}\n说法：{FORM[m['form']]}\n{j.get('lt') or LVTEXT[m['lv']]}\n"
         f"要求：每句 3 到 22 个字，口语、长短不一、用词不同；只说这一件事，别提别的；不要出现数字和英文。"
         + (f"每句要出现这些词里的至少一个：{a.must.replace('|', '、')}。" if a.must else "") + "输出 JSON：{\"s\":[8 句]}")
    return clean(chat(p, arr(8, 8), temp=0.9), 2, 30)


def options(a, rng):
    """容易混的几件事，打乱。返回 (选项文字, 键)。"""
    ids = [a] + CONF[a]
    opt = []
    for x in ids:
        for s in (1, -1):
            if (x, s) not in _SKIP and (MOVES[x].up if s > 0 else MOVES[x].down):
                opt.append((x, s))
    rng.shuffle(opt)
    return opt


def verify_single(j):
    """两次、选项顺序不同，都要认出是同一件事、同一个方向。"""
    for k in range(2):
        rng = random.Random(zlib.crc32(j["q"].encode()) + k)
        opt = options(j["m"]["a"], rng)
        letters = "ABCDEFGHIJ"[: len(opt) + 1]
        if j["m"]["form"] == "想要":
            rows = "\n".join(f"{c}. {nm({'a': x, 's': s})}（{why({'a': x, 's': s})}）" for c, (x, s) in zip(letters, opt))
            ask = "用户想让照片怎么变？选最贴切的一个"
        else:
            rows = "\n".join(f"{c}. {STATE[x, s]}" for c, (x, s) in zip(letters, opt))
            ask = "用户嫌照片现在是什么样？选最贴切的一个"
        p = f"用户对修图软件说：“{j['q']}”\n{ask}：\n{rows}\n{letters[-1]}. 都不是\n只输出 JSON：{{\"c\":\"字母\"}}"
        r = chat(p, pick_schema(letters), temp=0, max_tokens=20)
        if not r:
            return None
        i = letters.index(r["c"]) if r.get("c") in letters else -1
        if not (0 <= i < len(opt)) or opt[i] != (j["m"]["a"], j["m"]["s"]):
            return {"ok": False}
    return {"ok": True}


_BITRE = re.compile("有点|有些|太(?!阳)|偏(?!.?(?:暖|冷|一))")


def text_ok(q, m):
    a = MOVES[m["a"]]
    if re.search(r"[A-Za-z0-9]", q):
        return False
    if a.must and not re.search(a.must, q):
        return False
    if a.ban and re.search(a.ban, q):
        return False
    if m["form"] == "想要" and _BITRE.search(q) and not effects._WANT.search(q):
        return False                                             # “有点冷”说出来是嫌冷
    if m["form"] != "想要" and effects._WANT.search(q) and not re.search("不要|别|不想", q):
        return False                                             # 抱怨里混进了“想要”
    if re.search("这么|那么|降", q):                              # 本地词典对这几种说法会认反，不拿它当裁判
        return True
    n = normalize(q)                                              # 本地词典认成同一件事的反方向，说明这句有歧义
    return not any(h.kind == "axis" and h.obj.id == m["a"] and h.sign != m["s"] for h in effects.parse(n))


_CAN_COMPLAIN = set("亮 暗 暗沉 昏暗 深沉 暖 黄 冷 蓝 冷淡 绿 青绿 粉 紫红 鲜艳 艳丽 艳 浓 淡 素 锐 锐利 柔 软 朦胧 褪色 发旧 灰调 平缓".split())


def lexicon_rows():
    """直接用词典里的词套句式（不经过老师）。"""
    for a in effects.AXES:
        if a.id in ("noise", "grain"):
            continue
        for s, same, opp in ((1, a.adj_up, a.adj_down), (-1, a.adj_down, a.adj_up)):
            same, opp = ([w for w in ws if not w.endswith(("一点", "一些", "些", "matte"))] for ws in (same, opp))
            for w in same:
                for t, lv in (("{}一点", "轻"), ("再{}一些", "轻"), ("更{}", "中"), ("调{}", "中"), ("{}很多", "重"), ("非常{}", "重")):
                    yield t.format(w), {"a": a.id, "s": s, "lv": lv, "form": "想要"}
            for w in opp:
                for t in ("太{}了", "有点{}", "整体有些{}", "别那么{}", "不要太{}", "不想要这么{}", "看着很{}，不好看", "照片{}过头了"):
                    if t in ("有点{}", "整体有些{}", "看着很{}，不好看") and w not in _CAN_COMPLAIN:
                        continue                                  # “有点温馨”不是在抱怨
                    yield t.format(w), {"a": a.id, "s": s, "lv": "中", "form": "抱怨"}
        for w in a.noun:
            if w in ("颜色", "色彩", "细节", "质感", "雾", "薄雾", "雾气", "冷暖", "暗角", "晕影", "褪色感", "胶片灰"):
                continue
            up = a.noun_sign
            for t, d, lv in (("{}高一点", up, "轻"), ("{}低一点", -up, "轻"), ("{}降一些", -up, "轻"), ("{}加高", up, "中"), ("减{}", -up, "中"), ("{}太高了", -up, "中"),
                             ("{}不够", up, "中"), ("{}别这么高", -up, "中"), ("不要这么高的{}", -up, "中")):
                yield t.format(w), {"a": a.id, "s": d, "lv": lv, "form": "想要"}


# ---------------------------------------------------------------------------
# 抱怨：毛病 × 东西 × 说法
# ---------------------------------------------------------------------------
SCENES = "室内聚餐 毕业合影 孩子过生日 婚礼现场 旅游留影 家里的猫 一桌菜 夜市 海边 演唱会 咖啡馆 办公室 证件照 全家福 网店商品 花 老房子 汽车 商场 地铁里 日落 树林 教室 运动会 窗边的人 逆光自拍".split()
OBJ = {("bright", 1): SCENES, ("bright", -1): SCENES + ["烛光", "夜里的街道", "路灯下"],
       ("highlights", 1): "云彩 婚纱 灯泡 阳台外面 白T恤 雪地 浪花 额头 白盘子 白猫 水面反光 灯牌 书页 瀑布 白花 玻璃杯".split(),
       ("shadows", 1): "黑西装 黑狗 树荫底下 车底 屋檐下面 桌子底下 眼窝 山的背光面 黑键盘 墙角 帽子底下 黑裙子 巷子深处 背包".split(),
       ("shadows", -1): "黑西装 夜空 黑背景 影子 黑猫 舞台背景".split(),
       ("warm", 1): "白墙 米饭 雪 白衬衫 木桌 早餐 亮灯的房间 街道 病房 面包 蜡烛".split(),
       ("warm", -1): "白墙 白纸 餐厅灯光 白裙子 白猫 床单 奶油蛋糕 瓷砖 盘子 沙发".split(),
       ("tint", 1): "办公室日光灯 地铁站 停车场 医院走廊 游泳馆 白墙 教室 车窗玻璃 树林里的人 白衣服".split(),
       ("tint", -1): "白墙 雪 舞台灯 日落 白衬衫 夜景 云 桌布".split(),
       ("sat", 1): "花 水果 衣服 气球 晚霞 游乐园 彩虹 集市 菜 油画".split(), ("sat", -1): "花 衣服 霓虹灯 水果 晚霞 玩具 滤镜 蛋糕".split(),
       ("contrast", 1): "远山 高楼 黑白照片 人像 夜景 阴天 石头 雕塑".split(), ("contrast", -1): "中午太阳下的人 侧光的脸 高楼 窗边 沙滩 舞台 雪山".split(),
       ("clear", 1): "远处的山 城市天际线 隔着玻璃拍的 飞机窗外 雨天 湖面 雪地 展柜 车窗外 早上的田野".split(),
       ("clarity", 1): "睫毛 猫毛 招牌上的字 树叶 砖墙 人脸 手工 花蕊 商品标签 羽毛".split(), ("clarity", -1): "皮肤毛孔 发丝 树叶边缘 楼房边缘 草地 水面 衣服纹理".split(),
       ("noise", 1): "夜空 墙面 演唱会 脸 黑背景 晚上的房间 桌面 湖面".split(), ("vignette", 1): "合影 白墙 商品 花".split(), ("vignette", -1): "天空 白墙 合影 风景 雪地 证件照".split(),
       ("sky", 1): "天空 海 湖 海平面 云和天 泳池".split(), ("sky", -1): "天空 海 湖 泳池 河".split(),
       ("green", 1): "草坪 竹林 绿萝 稻田 茶园 树叶 盆栽 山坡".split(), ("green", -1): "草坪 竹林 荷叶 稻田 茶园 树叶 足球场 山坡".split(),
       ("green_lum", 1): "树叶 竹林 盆栽 松树 草坪".split(), ("green_lum", -1): "草坪 嫩叶 稻田 荷叶".split(),
       ("skin", 1): "脸 手臂 宝宝 脖子 新娘 合影里的脸 腿".split(), ("skin", -1): "脸 手臂 宝宝 健身照 新郎".split(),
       ("skin_yellow", 1): "脸 手 脖子 宝宝 额头 合影里的脸".split(), ("skin_yellow", -1): "脸 手 宝宝 脖子".split(),
       ("rosy", 1): "脸 嘴唇和脸 宝宝 新娘 老人".split(), ("rosy", -1): "脸 鼻子 耳朵 宝宝 手 脸颊".split(),
       ("red", 1): "灯笼 口红 玫瑰 红裙子 草莓 红旗".split(), ("red", -1): "灯笼 口红 玫瑰 红裙子 草莓 红毛衣".split(),
       ("yellow", 1): "银杏 向日葵 柠檬 油菜花".split(), ("yellow", -1): "银杏 向日葵 柠檬 黄裙子 油菜花".split(),
       ("fade", -1): "黑西装 夜空 头盔 黑背景".split(), ("hi_tone", 1): "灯 云 白墙".split(), ("hi_tone", -1): "灯 云 窗户".split(),
       ("sh_tone", 1): "影子 墙角".split(), ("sh_tone", -1): "影子 墙角".split(), ("grain", 1): [], ("clear", -1): []}
GFORM = {"直说": "直接嫌弃", "反问": "用反问或疑问的口气（怎么、是不是、咋、为什么之类）", "比方": "打一个生活里的比方来形容",
         "现象": "只描述看到的现象（什么看不见了、什么变成什么样了），不评价", "半句": "很短，像随口一说，3 到 8 个字"}
# 说法里必须出现的字（按毛病的方向给，比按事给的 must 准）
GMUST = {("tint", 1): "绿|青", ("tint", -1): "紫|粉|洋红|品红", ("sky", 1): "天|云|海|湖|水|河|泳池", ("sky", -1): "天|云|海|湖|水|河|泳池",
         ("green", 1): "草|树|叶|植|竹|萝|稻|茶|盆栽|林|山", ("green", -1): "草|树|叶|植|竹|荷|稻|茶|球场|林|山", ("green_lum", 1): "草|树|叶|植|竹|盆栽|松|绿",
         ("green_lum", -1): "草|树|叶|植|竹|荷|稻|绿", ("skin", 1): "脸|皮肤|肤色|手|宝宝|脖子|新娘|腿|人", ("skin", -1): "脸|皮肤|肤色|手|宝宝|新郎|人",
         ("skin_yellow", 1): "黄|蜡", ("skin_yellow", -1): "青|冷|发灰|绿|蓝", ("rosy", 1): "血色|苍白|惨白|气色|没精神|红润|煞白", ("rosy", -1): "红",
         ("red", 1): "红|灯笼|口红|玫瑰|草莓", ("red", -1): "红|灯笼|口红|玫瑰|草莓", ("yellow", 1): "黄|银杏|向日葵|柠檬|油菜", ("yellow", -1): "黄|银杏|向日葵|柠檬|油菜",
         ("noise", 1): "噪|杂点|颗粒|麻点|杂色|脏|点点|粗糙", ("vignette", 1): "四周|边|角|周围", ("vignette", -1): "四周|边|角|周围", ("grain", 1): "颗粒|噪|光滑|数码|塑料|干净",
         ("hi_tone", 1): "高光|亮|灯|云|白", ("hi_tone", -1): "高光|亮|灯|云|白|窗", ("sh_tone", 1): "阴影|暗|影|角", ("sh_tone", -1): "阴影|暗|影|角"}
GBAN = {("warm", 1): "脸|皮肤|肤|天空|海|阴影|暗部|高光", ("warm", -1): "脸|皮肤|肤|阴影|暗部|高光", ("bright", 1): "四周|角落|天空", ("bright", -1): "四周|角落",
        ("sat", 1): "天空|草|脸|皮肤", ("sat", -1): "天空|草|脸|皮肤", ("tint", 1): "草|叶|皮肤", ("tint", -1): "皮肤|脸"}
# 近义的毛病：核对时认成这些也算对（按哪个调都说得通）
ACCEPT = {("bright", -1): {("highlights", 1)}, ("highlights", 1): {("bright", -1)}, ("shadows", 1): {("bright", 1)}, ("bright", 1): {("shadows", 1)},
          ("clear", 1): {("contrast", 1), ("fade", -1)}, ("contrast", 1): {("clear", 1)}, ("fade", -1): {("clear", 1)}, ("clarity", -1): {("contrast", -1)},
          ("contrast", -1): {("clarity", -1)}, ("clarity", 1): {("clear", 1)}, ("warm", -1): {("skin_yellow", 1)}, ("warm", 1): {("skin_yellow", -1)},
          ("red", -1): {("sat", -1)}, ("red", 1): {("sat", 1)}, ("yellow", 1): {("sat", 1)}, ("yellow", -1): {("sat", -1)}, ("green", 1): {("sat", 1)},
          ("green", -1): {("sat", -1)}, ("sky", 1): {("sat", 1)}, ("sky", -1): {("sat", -1)}, ("green_lum", 1): {("shadows", 1)}, ("sat", 1): {("clear", 1)},
          ("skin", 1): {("bright", 1)}, ("skin", -1): {("bright", -1)}, ("grain", 1): {("clarity", 1)}}


def grid_jobs():
    for (a, s), objs in OBJ.items():
        rng = random.Random(zlib.crc32(f"{a}{s}".encode()))
        pk = [(None, f) for f in GFORM] + [(o, f) for o in objs for f in rng.sample(list(GFORM), 2)]
        for o, f in pk:
            yield {"id": f"g{a}{s}{o}{f}", "o": o, "m": {"a": a, "s": s, "lv": "重" if rng.random() < 0.25 else "中", "form": f}}


def write_grid(j):
    m = j["m"]
    k = (m["a"], m["s"])
    hint = f"（具体是：{HINT4[k]}）" if j["id"].startswith("h") and k in HINT4 else ""
    p = (f"你在模拟普通人看到一张照片时对修图软件说的话。写 6 句不同的中文口语，都是在嫌弃照片。\n毛病：{STATE[k]}{hint}\n" +
         (f"照片里有：{j['o']}（每句都说到它，可以换个叫法）\n" if j["o"] else "") + f"说法：{GFORM[m['form']]}\n"
         f"要求：每句 3 到 22 个字；只说这一个毛病，不能说成反的，不说想要什么、不说怎么修；不要出现数字和英文。输出 JSON：{{\"s\":[6 句]}}")
    return clean(chat(p, arr(6, 6), temp=0.95), 3, 26)


def grid_ok(q, k):
    return not (re.search(r"[A-Za-z0-9\"“]", q) or (k in GMUST and not re.search(GMUST[k], q)) or (k in GBAN and re.search(GBAN[k], q))
                or re.search("想要|希望|帮我|调|改成|应该|滤镜|修图|不要|别", q))


def verify_grid(j):
    k = (j["m"]["a"], j["m"]["s"])
    for t in range(2):
        rng = random.Random(zlib.crc32(j["q"].encode()) + t)
        opt = [x for x in options(k[0], rng) if x != ("clear", -1) or k[0] == "clear"]   # 这一项什么都像，老师爱乱选
        letters = "ABCDEFGHIJ"[: len(opt) + 1]
        rows = "\n".join(f"{c}. {STATE[x]}" for c, x in zip(letters, opt))
        r = chat(f"用户看着照片说：“{j['q']}”\n用户嫌照片现在是什么样？选最贴切的一个：\n{rows}\n{letters[-1]}. 都不是\n只输出 JSON：{{\"c\":\"字母\"}}",
                 pick_schema(letters), temp=0, max_tokens=20)
        if not r:
            return None
        i = letters.index(r["c"]) if r.get("c") in letters else -1
        if not (0 <= i < len(opt)) or (opt[i] != k and opt[i] not in ACCEPT.get(k, ())):
            return {"ok": False, "pick": opt[i] if 0 <= i < len(opt) else None}
    return {"ok": True}


def short_jobs():
    for a in MOVES.values():
        for s in (1, -1):
            if (a.id, s) in _SKIP or not (a.up if s > 0 else a.down) or a.id in ("hi_tone", "sh_tone"):
                continue
            for b in range(2):
                yield {"id": f"s{a.id}{s}{b}", "m": {"a": a.id, "s": s, "lv": "中", "form": "想要"}}


def write_short(j):
    m = j["m"]
    a = MOVES[m["a"]]
    p = (f"写 8 个不同的、调色师常用的很短的中文指令（2 到 6 个字，动词开头，像“收光”“加料”这种干脆的说法），意思都是：{nm(m)}（{why(m)}）。"
         + (f"每个要出现这些词之一：{a.must.replace('|', '、')}。" if a.must else "") + "不要出现数字和英文。输出 JSON：{\"s\":[8 个]}")
    return clean(chat(p, arr(8, 8), temp=0.95), 2, 7)


def keep_jobs():
    return [{"id": f"k{k}{b}", "k": k} for k in KEEP for b in range(3)]


def write_keep(j):
    p = (f"用户让修图软件调照片，最后补了一句提醒：“{KEEP[j['k']][0]}”。写 10 句这句提醒的不同说法，中文口语，每句 2 到 10 个字，用“别、不要、可别、不想、保持、还是”这类词，"
         f"意思必须和“{KEEP[j['k']][0]}”一样，不加别的要求，不要出现“但是”，不要数字和英文。例如：{'、'.join(KEEP_TEXT[j['k']][:2])}。输出 JSON：{{\"s\":[10 句]}}")
    return clean(chat(p, arr(10, 10), temp=0.95), 2, 12)


def verify_keep(j):
    rng = random.Random(zlib.crc32(j["q"].encode()))
    ks = [j["k"]] + rng.sample([k for k in KEEP if k != j["k"] and k[:-1] != j["k"][:-1] and (k, j["k"]) not in (("bright~", "bright<"), ("bright<", "bright~"))], 5)
    rng.shuffle(ks)
    letters = "ABCDEFG"
    rows = "\n".join(f"{c}. {KEEP[k][0]}" for c, k in zip(letters, ks))
    r = chat(f"用户提醒修图软件：“{j['q']}”\n这句提醒是什么意思？\n{rows}\nG. 都不是，或者方向相反\n只输出 JSON：{{\"c\":\"字母\"}}", pick_schema(letters), temp=0, max_tokens=20)
    return {"ok": r.get("c") in letters[:6] and ks[letters.index(r["c"])] == j["k"]} if r else None


# ---------------------------------------------------------------------------
# 第四版补充：现象类抱怨、极重 / 极轻程度、亮暗分别染色、去偏色
# ---------------------------------------------------------------------------
HINT4 = {("clarity", -1): "锐化过头，东西边上一圈亮边白边，像描过线",
         ("grain", 1): "磨皮过头，皮肤像塑料、蜡像，没有纹理质感",
         ("highlights", 1): "白的、亮的东西过曝，上面的纹理层次全没了，成了一片白",
         ("shadows", 1): "黑的、暗的东西糊成一团，看不出细节",
         ("skin", 1): "人背光或在阴影里，脸黑乎乎的看不清",
         ("skin", -1): "闪光灯或强光把脸打得太白、发亮",
         ("noise", 1): "暗处、夜里拍的满是彩色小点，像撒了沙子",
         ("vignette", -1): "四个角、边缘发黑发暗",
         ("clear", 1): "整张发灰发雾，像隔了一层东西",
         ("sat", 1): "颜色褪了，发白发灰，像洗旧了"}
OBJ4 = {("highlights", 1): "台灯 手机屏幕 车灯 新娘的头纱 白球鞋 奶油 月亮 冰面 白色汽车 阳光照到的地板 银器 白纱窗帘".split(),
        ("shadows", 1): "黑头发 树林深处 地下室 黑皮鞋 隧道 黑色汽车 牛仔裤 衣柜里 黑书包 夜里的院子 深色窗帘".split(),
        ("skin", 1): "逆光的人 背光的脸 帽檐下的脸 窗前的人 树荫下的孩子 舞台下的观众".split(),
        ("skin", -1): "闪光灯下的脸 打了强光的人 舞台上的歌手 浓妆的新娘 灯下的宝宝".split(),
        ("noise", 1): "星空 夜景 晚上的客厅 唱歌的包厢 暗处的猫 酒吧 夜里的雪 黑衣服 月亮旁边".split(),
        ("clarity", -1): "楼的轮廓 人的边缘 头发边 树枝 电线 招牌上的字 山的轮廓".split(),
        ("grain", 1): "皮肤 脸 宝宝 手背 自拍 网红照".split(),
        ("vignette", -1): "合影 风景 白墙 室内 证件照 雪景 天空 海边 商品图".split(),
        ("clear", 1): "城市远景 隔着窗户 雨后的街 雾天的山 高楼 湖面 下雪天".split(),
        ("sat", 1): "旧衣服 花 水果 老照片 布料 墙画 菜 风景".split()}
GFORM4 = ["现象", "比方", "直说", "反问"]


def grid4_jobs():
    for (a, s), objs in OBJ4.items():
        rng = random.Random(zlib.crc32(f"4{a}{s}".encode()))
        pk = [(None, f) for f in GFORM4 for _ in range(2)] + [(o, f) for o in objs for f in rng.sample(GFORM4, 2)]
        for i, (o, f) in enumerate(pk):
            yield {"id": f"h{a}{s}{o}{f}{i}", "o": o, "m": {"a": a, "s": s, "lv": "中", "form": f}}


LV4 = {"极": "程度极重、夸张，用“拉满、拉到爆、到头、往死里、狠狠地、加倍、最大、要多少有多少”这类说法（每句换一种）",
       "轻": "程度很轻，用“一丁点、稍稍、微微、一点点就行、别太多”这类说法（每句换一种）"}
DEG_AXES = ("bright", "contrast", "warm", "sat", "clarity", "highlights", "shadows", "vignette", "sky", "green", "fade", "clear", "grain", "noise", "tint")


def degree_jobs():
    for a in DEG_AXES:
        for s in (1, -1):
            if (a, s) in _SKIP or not (MOVES[a].up if s > 0 else MOVES[a].down):
                continue
            for lv, nb in (("极", 3), ("轻", 1)):
                for b in range(nb):
                    yield {"id": f"d{a}{s}{lv}{b}", "m": {"a": a, "s": s, "lv": lv, "form": "想要"}, "lt": LV4[lv]}


SP_HUE = {"暖": 35, "黄": 45, "橙": 30, "冷": 210, "蓝": 215, "青": 185, "紫": 280, "粉": 330, "洋红": 320, "绿": 120}
SP_LIT, SP_DARK = ["亮部", "高光", "亮的地方", "亮处"], ["暗部", "阴影", "暗的地方", "暗处"]
SP_VERB = ["偏{}", "带点{}", "染点{}", "加点{}", "往{}走", "{}一点", "要{}", "压点{}进去"]


def split_rows(rng):
    """亮部、暗部分别染色（程序拼句，标签直接给分离色调）。"""
    def tok(side, h):
        return (f"{side}_warm+" if 25 <= h <= 50 else f"{side}_warm-" if 180 <= h <= 220 else None)
    words = list(SP_HUE)
    out = []
    for c1 in words:
        for c2 in words:
            if abs(SP_HUE[c1] - SP_HUE[c2]) < 40:
                continue
            for _ in range(2):
                a = rng.choice(SP_LIT) + rng.choice(SP_VERB).format(c1)
                b = rng.choice(SP_DARK) + rng.choice(SP_VERB).format(c2)
                q = a + rng.choice(["，", "，", "，然后", "，", " "]) + b if rng.random() < 0.6 else b + rng.choice(["，", "，", " "]) + a
                out.append((q, f"亮部染{c1}、暗部染{c2}", {"sp_hi_hue": SP_HUE[c1], "sp_hi_sat": 24, "sp_sh_hue": SP_HUE[c2], "sp_sh_sat": 28},
                            [t for t in (tok("hi", SP_HUE[c1]), tok("sh", SP_HUE[c2])) if t]))
    for c in ("青", "紫", "粉", "洋红", "绿"):                   # 只染一边、不是冷暖的颜色
        for side, names, key in (("亮部", SP_LIT, "hi"), ("暗部", SP_DARK, "sh")):
            for _ in range(3):
                d = {f"sp_{key}_hue": SP_HUE[c], f"sp_{key}_sat": 24 if key == "hi" else 28}
                out.append((rng.choice(names) + rng.choice(SP_VERB).format(c), f"{side}染{c}", d, []))
    return out


CAST = {"黄": ("warm", -1), "蓝": ("warm", 1), "绿": ("tint", 1), "紫": ("tint", -1), "粉": ("tint", -1), "洋红": ("tint", -1)}
CAST_T = ["不要带{}色", "去掉{}色", "把{}色去掉", "{}色太重了", "有股{}色调", "{}调去一去", "不想要这层{}色", "除掉{}色", "{}色调给我去了", "这层{}色看着难受"]


def cast_rows():
    for c, (a, s) in CAST.items():
        for t in CAST_T:
            yield t.format(c), {"a": a, "s": s, "lv": "中", "form": "抱怨"}


# ---------------------------------------------------------------------------
# 自然的多要求句子（老师整句写）
# ---------------------------------------------------------------------------
def multi_specs(n, seed=11):
    rng = random.Random(seed)
    sides = [(a.id, s) for a in MOVES.values() for s in (1, -1) if (a.id, s) not in _SKIP and (a.up if s > 0 else a.down)]
    for i in range(n):
        k = rng.choices([2, 3], [0.65, 0.35])[0]
        while True:
            pk = rng.sample(sides, k)
            ids = [x for x, _ in pk]
            if len(set(ids)) == k and not any(frozenset((a, b)) in _BAD for a in ids for b in ids if a != b):
                break
        mv = [{"a": a, "s": s, "lv": rng.choice(["轻", "中", "中", "重"]), "form": "想要"} for a, s in pk]
        keep = [k2 for k2 in rng.sample(list(KEEP), 1) if rng.random() < 0.3 and not KEEP[k2][2] & set(ids)]
        yield {"id": f"u{i}", "mv": mv, "keep": keep}


def write_multi(j):
    rows = [f"- {nm(m)}（{why(m)}）；{LVTEXT[m['lv']]}" + (f"；要出现这些词之一：{MOVES[m['a']].must.replace('|', '、')}" if MOVES[m["a"]].must else "")
            for m in j["mv"]] + [f"- 但是{KEEP[k][0]}" for k in j["keep"]]
    p = ("你在模拟普通人对修图软件说的话。写 4 句不同的中文口语，每句都必须把下面几件事全部说到，一件不漏，方向不能反，也不要加别的：\n" + "\n".join(rows) +
         "\n要求：每句 8 到 34 个字，连接方式多样（逗号、再、然后、同时、但是、别……），语序可以变；不要出现数字和英文。输出 JSON：{\"s\":[4 句]}")
    return clean(chat(p, arr(4, 4), temp=0.9), 6, 45)


def verify_multi(j):
    """逐项回读方向；句子里没提到的也算错。"""
    m = j["m"]
    a = MOVES[m["a"]]
    p = (f"用户对修图软件说：“{j['q']}”\n用户希望照片最后是哪样？\nA. {a.up_name}（{a.why_up}）\nB. {a.down_name or '相反'}（{a.why_down}）\nC. 没有提到这件事\n"
         "注意：抱怨“太 X / 有点 X”是希望往反方向。只输出 JSON：{\"c\":\"A\"}")
    r = chat(p, pick_schema("ABC"), temp=0, max_tokens=20)
    return {"ok": r.get("c") == ("A" if m["s"] > 0 else "B")} if r else None


# ---------------------------------------------------------------------------
# 意境：列概念 → 逐项选择题投票 → 参数
# ---------------------------------------------------------------------------
CATS = ["天气", "季节", "一天里的时间", "城市角落", "乡村", "大自然", "海与水", "山野", "室内灯光", "食物饮料", "心情（高兴、难过、平静、生气、害怕、期待等）",
        "人的气质（高冷、甜美、沉稳、野性等）", "负面情绪", "正面情绪", "人生阶段", "年代", "影像介质（胶卷、录像、拍立得等）", "电影类型", "绘画种类", "材质触感",
        "国家和城市", "节日", "音乐类型", "文学意象", "神话与幻想", "交通与旅途", "工作与校园", "动物与植物", "时尚与杂志", "网络流行的照片风格", "夜晚",
        "梦与回忆", "运动与力量", "安静", "温馨家庭", "科技与未来", "古风", "气味与味道", "温度与体感", "宗教与仪式"]


def list_moods(j):
    kind = ["2 到 4 个字的形容词或情绪词", "3 到 8 个字、人们最常用来说照片感觉的短语", "4 到 12 个字、有画面感的场景"][j["k"]]
    p = (f"列出 30 个和“{j['cat']}”有关、普通人会用来形容照片整体氛围或色调的中文词语，要求是{kind}，彼此不同。"
         "不要写人名、作品名、品牌名。输出 JSON：{\"s\":[...]}")
    return clean(chat(p, arr(20, 30), temp=0.9, max_tokens=900), 2, 16)


LOOK_CATS = ["网上流行的修图风格", "胶卷和老相机拍出来的味道", "年代感", "电影和电视剧的调色", "动漫、游戏和插画的画风", "绘画和艺术流派",
             "各个国家、城市、地方的照片风格", "两种颜色搭配出来的色调", "时尚杂志和广告大片", "人像的肤色和妆感", "夜景、霓虹和灯光",
             "不同味道的黑白照片", "季节和天气的调色", "美食和商品照的调色", "亚文化、音乐和街头", "婚纱、写真和证件照", "旅行和风光摄影"]


def list_looks(j):
    kind = ["2 到 6 个字、带“风、感、调、色、味、系”这类字的风格名", "4 到 12 个字、修图时会说的“XX那种色调 / XX的味道”"][j["k"]]
    p = (f"列出 30 个和“{j['cat']}”有关、普通人修图时会说的有名字的风格或色调，要求是{kind}，彼此不同，大家一听就知道大概是什么颜色。"
         "不要写人名、作品名。输出 JSON：{\"s\":[...]}")
    return clean(chat(p, arr(20, 30), temp=0.9, max_tokens=900), 2, 16)


DIMS = {
    "bright": ("明暗", [(-1, "更暗"), (0, "差不多"), (1, "更亮")], {"exposure", "shadows"}),
    "contrast": ("明暗反差", [(-1, "更柔、反差更小"), (0, "差不多"), (1, "更硬朗、反差更大")], {"contrast"}),
    "warm": ("冷暖", [(-1, "偏冷偏蓝"), (0, "差不多"), (1, "偏暖偏黄")], {"temp"}),
    "sat": ("颜色浓淡", [(-3, "黑白、没有颜色"), (-1, "更淡更素"), (0, "差不多"), (1, "更浓更鲜艳")], {"saturation", "vibrance"})}
MOOD_KEYS = {"exposure": 0.8, "contrast": 40, "highlights": 45, "shadows": 35, "temp": 35, "tint": 16, "vibrance": 35, "saturation": 45, "clarity": 30,
             "fade": 35, "grain": 30, "vignette": 30}
MOOD_SCHEMA = {"type": "object", "properties": {"params": {"type": "array", "minItems": 1, "maxItems": 7, "items": {
    "type": "object", "properties": {"key": {"type": "string", "enum": list(MOOD_KEYS)}, "value": {"type": "number"}},
    "required": ["key", "value"], "additionalProperties": False}}}, "required": ["params"], "additionalProperties": False}


def vote_mood(j):
    """老师直接给参数三次（取一致的），再做选择题两次（选项顺序不同），两边方向打架的滑块不要。"""
    sl = "、".join(f"{k}（{adjust.SLIDERS[k][0]}，{'-' if adjust.SLIDERS[k][1] < 0 else ''}{v} 到 {v}）" for k, v in MOOD_KEYS.items())
    p = (f"你是资深调色师。把一张普通、正常的照片调成“{j['mood']}”的感觉，只调整体。先想它的明暗、冷暖、颜色浓淡、软硬，再选 2 到 6 个真正需要动的滑块给数值，"
         f"不需要的不要写；颗粒、褪色、暗角只有旧照片、胶片、压抑这类感觉才用；正数是更亮、更暖、更艳、更硬。\n滑块：{sl}\n"
         "输出 JSON：{\"params\":[{\"key\":\"滑块\",\"value\":数值}]}")
    direct = []
    for _ in range(3):
        r = chat(p, MOOD_SCHEMA, temp=0.7, max_tokens=260)
        if not r:
            return None
        direct.append({x["key"]: x["value"] for x in r["params"] if x["key"] in MOOD_KEYS})
    votes = {}
    for k, (n, opt, _keys) in DIMS.items():
        vs = []
        for t in range(2):
            o = opt[::-1] if t else opt
            letters = "ABCD"[: len(o)]
            q = (f"和一张普通的白天照片相比，“{j['mood']}”这种感觉的照片，{n}是怎样的？\n" + "\n".join(f"{c}. {x}" for c, (_v, x) in zip(letters, o)) +
                 "\n只输出 JSON：{\"c\":\"字母\"}")
            r = chat(q, pick_schema(letters), temp=0, max_tokens=20)
            if not r or r.get("c") not in letters:
                return None
            vs.append(o[letters.index(r["c"])][0])
        votes[k] = vs
    return {"direct": direct, "votes": votes}


def mood_params(r):
    d = {}
    for k, cap in MOOD_KEYS.items():
        vs = [float(x.get(k, 0)) for x in r["direct"]]
        if k == "exposure":                                       # 老师有时把曝光当成百分数写
            vs = [v if abs(v) <= 1.5 else 0.2 if v > 0 else -0.2 for v in vs]
        pos, neg = sum(v > 0 for v in vs), sum(v < 0 for v in vs)
        if max(pos, neg) >= 2 and min(pos, neg) == 0:
            v = float(np.median(vs))
            if k in ("grain", "fade", "vignette") and max(pos, neg) < 3:
                continue
            d[k] = max(-cap, min(cap, v))
    for k in ("grain", "fade"):
        if d.get(k, 0) < 0:
            d.pop(k)
    if d.get("vignette", 0) > 0:                                  # 老师常把“加暗角”写成正数
        d["vignette"] = -d["vignette"]
    for k, (_n, _o, keys) in DIMS.items():
        a, b = r["votes"][k]
        sup = [float(x.get(key, 0)) for key in keys for x in r["direct"] if float(x.get(key, 0)) * a > 0]
        opp = any(float(x.get(key, 0)) * a < 0 for key in keys for x in r["direct"])
        if a and b and (a > 0) == (b > 0):
            for key in keys:                                      # 选择题两次都往反方向：这一项不要
                if d.get(key, 0) * a < 0:
                    d.pop(key)
            if k == "sat" and a == b == -3:
                d.pop("vibrance", None)
                d["saturation"] = -100
            elif not any(x in d for x in keys) and not (k == "bright" and a < 0) and sup and not opp:   # 选择题很确定、直接给参数时漏了：补一点
                d.update({"bright": {"exposure": 0.25 * a}, "contrast": {"contrast": 12 * a}, "warm": {"temp": 14 * a},
                          "sat": {"vibrance": 16} if a > 0 else {"saturation": -16}}[k])
    if d.get("exposure", 0) < 0:                                  # “和普通白天照片比”几乎什么都更暗：要两边都说暗才算，幅度打折
        if r["votes"]["bright"] == [-1, -1]:
            d["exposure"] *= 0.7
        else:
            d.pop("exposure")
    return d if len(d) >= 2 or d.get("saturation") == -100 else {}


def write_mood(j):
    p = (f"你在模拟普通人对修图软件说的话。用户想把照片调成“{j['mood']}”的感觉。写 4 句不同的中文口语，每句 2 到 18 个字，"
         "第 1 句最短、只说感觉，后面的可以换词、打比方；都要让人明白是这种感觉，不要说具体的参数，不要说与此矛盾的要求。输出 JSON：{\"s\":[4 句]}")
    return clean(chat(p, arr(4, 4)), 2, 26)


# ---------------------------------------------------------------------------
# 局部 / 非调色 / 含糊的求助
# ---------------------------------------------------------------------------
LOCAL_KINDS = {
    "subject": ("只调整画面里某一个人或某一样东西的亮度或颜色（对象各不相同：衣服、动物、物件、某个人……），别的地方不动", ["select_subject", "mask"],
                ["选择主体或用对象选择选出那一部分", "新建调整图层，选区会变成蒙版，只改那里"]),
    "bg": ("只调整背景或天空，主体不要变", ["select_subject", "mask"], ["选择主体，再反选得到背景", "新建调整图层，选区会变成蒙版"]),
    "blur": ("让背景模糊、突出前面的主体", ["portrait_blur", "select_subject"], ["人像虚化，或选择主体后反选再做镜头模糊"]),
    "remove": ("去掉画面里多余的某个人或东西（对象各不相同）", ["heal", "content_fill"], ["小东西用污点修复画笔，大的套索圈住后内容识别填充"]),
    "swap": ("把背景或天空换成另外一种", ["sky", "remove_background"], ["天空用天空替换；背景用去除背景再置入新图"]),
    "face": ("修一修脸上的小问题：痘、斑、皱纹、眼袋、牙齿黄、头发乱（每句说一个）", ["heal", "dodge_burn"], ["小瑕疵用污点修复画笔点一下", "只提亮或减淡某处用减淡工具或选区加调整图层"]),
    "keep_color": ("只留画面里某一样东西的颜色（对象各不相同），别的地方全变成黑白", ["select_subject", "mask"],
                   ["选择主体或用对象选择选出要留颜色的东西，再反选", "新建调整图层把饱和度拉到最低，只作用在反选的部分"]),
    "makeup": ("只给脸上某一小块上妆：腮红、口红、眼影、美瞳、唇色（每句说一个，对象各不相同）", ["select_subject", "mask"],
               ["用套索或快速选择选出那一小块", "新建调整图层，只改那一块的颜色"]),
}
LOCAL_CUE = re.compile("只|单独|别的|其[他它余]|不动|别动|不变|原样|背景|后面|后景|换成|换个|换掉|去掉|去除|抹|删|弄没|P掉|擦|虚化|模糊|糊|那[个只条根件辆块盏朵棵张些]|这[个只条根件辆块盏朵棵]"
                       "|左边|右边|上面|下面|旁边|路人|痘|斑|皱|眼袋|黑眼圈|牙|头发|腮红|口红|眼影|美瞳|唇")
CHAT_KINDS = ["问天气、时间、新闻", "闲聊或打招呼、道谢", "让它写文案、诗、代码或翻译", "算数或常识问题", "问软件怎么安装、收费、更新、怎么保存文件",
              "说自己今天的心情或身体状况，跟照片没关系", "软件出问题了（卡住、打不开、找不到面板）", "问软件有没有某个和调色无关的功能（视频、文字、打印、备份、改名等）"]


def write_local(j):
    p = (f"你在模拟普通人对修图软件说的话。写 20 句不同的中文口语，意思都是：{LOCAL_KINDS[j['kind']][0]}。"
         "每句 4 到 24 个字，对象各不相同，要说清楚是哪一部分。输出 JSON：{\"s\":[...]}")
    return clean(chat(p, arr(20, 30), temp=1.0, max_tokens=900), 4, 30)


def write_chat(j):
    p = (f"写 20 句普通人会对一个软件助手说的、和照片调色完全无关的中文话，类型：{j['kind']}。每句 2 到 20 个字，各不相同。输出 JSON：{{\"s\":[...]}}")
    return clean(chat(p, arr(20, 30), temp=1.0, max_tokens=900), 2, 30)


def write_vague(j):
    p = ("写 25 句普通人会对修图软件说的中文话：只说照片不对劲或请它帮忙修好，但没有说是哪里不对、也没说想要什么风格。"
         f"每句 4 到 18 个字，各不相同，第 {j['k'] + 1} 批。输出 JSON：{{\"s\":[...]}}")
    return clean(chat(p, arr(20, 25), temp=1.0, max_tokens=900), 3, 24)


# ---------------------------------------------------------------------------
# 样本
# ---------------------------------------------------------------------------
def rand_stats(rng):
    mean = rng.uniform(0.2, 0.7)
    return PhotoStats(mean, rng.choice([0.0, 0.02, 0.05, rng.uniform(0.02, 0.18)]), rng.uniform(max(0.6, min(0.95, mean + 0.15)), 1.0),
                      rng.choice([0, 0, 0.005, rng.uniform(0, 0.06)]), rng.choice([0, 0, 0.01, rng.uniform(0, 0.08)]),
                      rng.uniform(0.1, 0.55), rng.uniform(-70, 30), rng.uniform(-40, 100), rng.uniform(0, 0.8))


SYSTEM = llm.RETOUCH_SYSTEM                                     # 提示词以影匣里的为准：训练和使用必须一模一样


def user_text(q, st):
    return llm.retouch_user(q, st)


def sample(q, reply, params, features=(), steps=(), st=None, src=""):
    out = {"reply": reply, "features": list(features), "params": params, "steps": list(steps)}
    return {"messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user_text(q, st)},
                         {"role": "assistant", "content": json.dumps(out, ensure_ascii=False)}], "src": src, "q": q}


def style_params(st_):
    d0 = adjust.default_params()
    skip = ("lv_hi", "lv_gamma", "lv_out_hi", "sp_hi_hue", "sp_sh_hue")
    d = {k: float(st_.params[k]) - float(d0[k]) for k in adjust.SLIDERS if k not in skip}
    d.update({k: int(st_.params[k]) for k in ("sp_hi_hue", "sp_sh_hue") if st_.params[k.replace("hue", "sat")]})
    d.update({"hsl:" + b: tuple(v) for b, v in st_.params["hsl"].items() if any(v)})
    return {k: v for k, v in d.items() if v}


def main(minutes: float):
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    end = t0 + minutes * 60
    rng = random.Random(5)

    def until(f):
        return t0 + minutes * 60 * f
    # ---- 老师写 -----------------------------------------------------------
    for f in OUT.parent.joinpath("data4").glob("*_*.jsonl"):          # 1–20 步的结果接着用
        if not (OUT / f.name).exists():
            (OUT / f.name).write_bytes(f.read_bytes())
    sg = pmap(write_single, list(single_jobs()), OUT / "1_single.jsonl", until(0.2))
    vj = [{"id": f"{r['id']}_{i}", "q": s, "m": r["m"]} for r in sg for i, s in enumerate(r["s"]) if text_ok(s, r["m"])]
    print("一件事：写了", sum(len(r["s"]) for r in sg), "过字面检查", len(vj), flush=True)
    vs = pmap(verify_single, vj, OUT / "2_single_ok.jsonl", until(0.4))
    frag = [r for r in vs if r["ok"]]
    print("一件事：认出率", f"{len(frag) / max(1, len(vs)):.0%}", dict(Counter(r["m"]["form"] for r in frag)), flush=True)
    if len(frag) < 600:
        raise SystemExit("核对过的说法太少，停止（不往下训练）")
    mu = pmap(write_multi, list(multi_specs(320)), OUT / "3_multi.jsonl", until(0.5))
    mvj = [{"id": f"{r['id']}_{i}_{k}", "q": s, "m": m} for r in mu for i, s in enumerate(r["s"]) if not re.search(r"[A-Za-z0-9]", s)
           for k, m in enumerate(r["mv"])]
    mok = {r["id"]: r["ok"] for r in pmap(verify_multi, mvj, OUT / "4_multi_ok.jsonl", until(0.6))}
    moods = pmap(list_moods, [{"id": f"l{i}_{k}", "cat": c, "k": k} for i, c in enumerate(CATS) for k in range(3)], OUT / "5_moods.jsonl", until(0.65))
    names = []
    for r in moods:
        for s in r["s"]:
            if not re.search(r"[A-Za-z0-9]", s) and not leaks(s, True) and s not in names:
                names.append(s)
    rng.shuffle(names)
    print("概念", len(names), flush=True)
    if len(names) < 300:
        raise SystemExit("概念太少，停止（不往下训练）")
    had = [json.loads(x)["mood"] for x in (OUT / "6_votes.jsonl").read_text(encoding="utf-8").splitlines()]
    names = [s for s in had if not leaks(s, True)]                # 第五版不再加意境，时间留给风格名
    mv_ = pmap(vote_mood, [{"id": "m" + s, "mood": s} for s in names], OUT / "6_votes.jsonl", until(0.9))
    mt = pmap(write_mood, [{"id": r["id"], "mood": r["mood"], "votes": r["votes"], "direct": r["direct"]} for r in mv_], OUT / "7_mood_text.jsonl", until(0.97))
    loc = pmap(write_local, [{"id": f"o{k}{i}", "kind": k} for k in LOCAL_KINDS for i in range(5)], OUT / "8_local.jsonl", end)
    cht = pmap(write_chat, [{"id": f"c{i}_{n}", "kind": k} for i, k in enumerate(CHAT_KINDS) for n in range(3)], OUT / "9_chat.jsonl", end)
    vag = pmap(write_vague, [{"id": f"v{k}", "k": k} for k in range(4)], OUT / "10_vague.jsonl", end)

    gw = pmap(write_grid, list(grid_jobs()), OUT / "11_grid.jsonl", end)
    gj, gs = [], set()
    for r in gw:
        for i, s in enumerate(r["s"]):
            if grid_ok(s, (r["m"]["a"], r["m"]["s"])) and normalize(s) not in gs:
                gs.add(normalize(s))
                gj.append({"id": f"{r['id']}_{i}", "q": s, "m": r["m"], "o": r["o"]})
    gv = pmap(verify_grid, gj, OUT / "12_grid_ok.jsonl", end)
    print("抱怨：写了", sum(len(r["s"]) for r in gw), "过字面检查", len(gj), "认出", sum(r["ok"] for r in gv), flush=True)
    sh = pmap(write_short, list(short_jobs()), OUT / "13_short.jsonl", end)
    sv = [r for r in pmap(verify_single, [{"id": f"{r['id']}_{i}", "q": s, "m": r["m"]} for r in sh for i, s in enumerate(r["s"]) if text_ok(s, r["m"])],
                          OUT / "14_short_ok.jsonl", end) if r["ok"]]
    kw = pmap(write_keep, keep_jobs(), OUT / "15_keep.jsonl", end)
    kv = pmap(verify_keep, [{"id": f"{r['id']}_{i}", "q": s, "k": r["k"]} for r in kw for i, s in enumerate(r["s"]) if not re.search("但|[A-Za-z0-9]", s)],
              OUT / "16_keep_ok.jsonl", end)
    ktext = {k: list(dict.fromkeys(KEEP_TEXT[k] + [r["q"] for r in kv if r["ok"] and r["k"] == k])) for k in KEEP}
    print("短语", len(sv), "提醒", {k: len(v) for k, v in ktext.items()}, flush=True)
    g4 = pmap(write_grid, list(grid4_jobs()), OUT / "17_grid4.jsonl", end)
    g4j = []
    for r in g4:
        for i, s in enumerate(r["s"]):
            if grid_ok(s, (r["m"]["a"], r["m"]["s"])) and normalize(s) not in gs:
                gs.add(normalize(s))
                g4j.append({"id": f"{r['id']}_{i}", "q": s, "m": r["m"], "o": r["o"]})
    g4v = pmap(verify_grid, g4j, OUT / "18_grid4_ok.jsonl", end)
    print("现象类抱怨：写了", sum(len(r["s"]) for r in g4), "过字面检查", len(g4j), "认出", sum(r["ok"] for r in g4v),
          dict(Counter(f"{r['m']['a']}{r['m']['s']:+d}" for r in g4v if r["ok"])), flush=True)
    dw = pmap(write_single, list(degree_jobs()), OUT / "19_degree.jsonl", end)
    dv = [r for r in pmap(verify_single, [{"id": f"{r['id']}_{i}", "q": s, "m": r["m"]} for r in dw for i, s in enumerate(r["s"]) if text_ok(s, r["m"])],
                          OUT / "20_degree_ok.jsonl", end) if r["ok"]]
    print("程度：认出", len(dv), dict(Counter(r["m"]["lv"] for r in dv)), flush=True)
    lk = pmap(list_looks, [{"id": f"s{i}_{k}", "cat": c, "k": k} for i, c in enumerate(LOOK_CATS) for k in range(2)], OUT / "21_looks.jsonl", end)
    style_words = [w for st_ in effects.STYLES for w in st_.words if len(w) >= 2]
    had_moods = {r["mood"] for r in mv_}
    looks = []
    for r in lk:
        for s in r["s"]:
            if (not re.search(r"[A-Za-z0-9]", s) and not leaks(s, True) and s not in looks and s not in had_moods
                    and not any(w in s for w in style_words)):
                looks.append(s)
    rng.shuffle(looks)
    print("风格名", len(looks), flush=True)
    lv_ = pmap(vote_mood, [{"id": "m" + s, "mood": s} for s in looks[:420]], OUT / "22_look_votes.jsonl", end)
    lt = pmap(write_mood, [{"id": r["id"], "mood": r["mood"], "votes": r["votes"], "direct": r["direct"]} for r in lv_], OUT / "23_look_text.jsonl", end)

    # ---- 拼样本 -----------------------------------------------------------
    data, seen, drop = [], set(), Counter()

    def put(q, *a, mood=False, **k):
        n = normalize(q)
        if n in seen:
            return
        if leaks(q, mood):
            drop["和测评题相近"] += 1
            return
        seen.add(n)
        data.append(sample(q, *a, **k))

    def put_moves(q, mv, keeps=(), src="", with_stats=0.3):
        st = rand_stats(rng) if not keeps and rng.random() < with_stats else None
        d = fit(move_params(mv, None), keeps, toks(mv))
        if d is None:
            drop["色卡核对不过 " + src] += 1
            return
        if st is not None:                                        # 按照片现状收放（收放后幅度变小是有意的，不再核对幅度）
            d = move_params(mv, st)
        put(q, "、".join([nm(m) for m in mv] + [KEEP[k][0] for k in keeps]), to_items(d), st=st, src=src)
    bank: dict[tuple, list] = {}
    lex = [(q, m) for q, m in lexicon_rows() if (not MOVES[m["a"]].must or re.search(MOVES[m["a"]].must, q))
           and not (MOVES[m["a"]].ban and re.search(MOVES[m["a"]].ban, q))]
    rng.shuffle(lex)
    comp, comp4 = {}, {}
    for src_, dst in ((gv, comp), (g4v, comp4)):
        for r in src_:
            if r["ok"] and not leaks(r["q"], False):
                dst.setdefault((r["m"]["a"], r["m"]["s"]), []).append((r["q"], r["m"]))
    for k in comp4:                                               # 第四版补的排在前面，限量时先留
        rng.shuffle(comp4[k])
    for k in comp:
        rng.shuffle(comp[k])
    for k, v in comp4.items():
        comp[k] = v[:60] + comp.get(k, [])
    print("每种抱怨", {f"{a}{s:+d}": len(v) for (a, s), v in sorted(comp.items(), key=lambda t: len(t[1]))}, flush=True)
    short = [(r["q"], r["m"]) for r in sv]
    rows = [(q, m, "single") for q, m in [(r["q"], r["m"]) for r in frag] + lex[:900]] + [(q, m, "short") for q, m in short]
    rows += [(q, m, "gripe") for v in comp.values() for q, m in v[:110]]
    rows += [(r["q"], r["m"], "degree") for r in dv] + [(q, m, "cast") for q, m in cast_rows()]
    for q, m, src in rows:                                        # 程度题不按照片现状收放，幅度要留住
        put_moves(q, [m], src=src, with_stats=0 if src == "degree" else 0.2 if src in ("gripe", "cast") else 0.3)
        bank.setdefault((m["a"], m["s"]), []).append((q, m))
    for q, reply, d, tk in split_rows(rng):
        e = fit(d, [], tk)
        if e is None:
            drop["色卡核对不过 split"] += 1
            continue
        put(q, reply, to_items(e), src="split")
    join = ["，", "，", "，再", "，然后", "，同时", "，另外", "、", " ", "", ""]
    but = ["，但是", "，但", "，不过", "，", "，只是"]
    keys = sorted(bank)
    for _ in range(6000):                                         # 拼接：两到四件事，有时带“别动”
        k = rng.choices([1, 2, 3, 4], [0.2, 0.35, 0.3, 0.15])[0]
        pk = rng.sample(keys, k)
        ids = [a for a, _ in pk]
        if len(set(ids)) < k or any(frozenset((a, b)) in _BAD for a in ids for b in ids if a != b):
            continue
        fr = []
        for x in pk:
            c = [z for z in bank[x] if len(z[0]) <= 12]
            if not c:
                break
            sc = [z for z in short if (z[1]["a"], z[1]["s"]) == x]
            fr.append(rng.choice(sc) if sc and rng.random() < 0.3 else rng.choice(c))
        if len(fr) < k:
            continue
        ks = [] if k > 1 and rng.random() < 0.6 else [rng.choice(list(KEEP))]
        if any(KEEP[x][2] & set(ids) for x in ks):
            continue
        q = fr[0][0]
        for z in fr[1:]:
            j_ = rng.choice(join)
            if not j_ and (len(z[0]) > 6 or len(q) > 10 or re.search("[，。、！？ ]$", q)):   # 连写只用在短说法之间（“压高光提阴影”）
                j_ = "，"
            q += j_ + z[0]
        for x in ks:
            t = rng.choice(ktext[x])
            q = q + rng.choice(but) + t if rng.random() < 0.85 else t + "，" + q
        put_moves(q, [z[1] for z in fr], ks, src="compose")
    for r in mu:
        for i, s in enumerate(r["s"]):
            if all(mok.get(f"{r['id']}_{i}_{k}") for k in range(len(r["mv"]))) and all(
                    not MOVES[m["a"]].must or re.search(MOVES[m["a"]].must, s) for m in r["mv"]):
                put_moves(s, r["mv"], r["keep"], src="multi")
    # 风格、风格 + 例外 / 再加一点
    exc = {"tint>": "tint", "tint<": "tint", "vignette": "vignette", "grain": "grain", "fade": "fade", "warm<": "warm", "warm>": "warm", "hi<": "hi", "sat<": "sat", "sh>": "sh", "contrast<": "contrast",
           "bright>": "bright", "sat>": "sat", "contrast>": "contrast", "bright<": "bright", "skin~": "skin"}
    for st_ in effects.STYLES:
        d = style_params(st_)
        for w in [w for w in st_.words if len(w) >= 2]:
            for t in ("{}", "想要{}的感觉", "调成{}风格", "来点{}", "{}一点"):
                put(t.format(w), st_.name, to_items(d), src="style")
            for _ in range(14):
                k = rng.choice(list(exc))
                e = fit(d, [k], [])
                if e is None:
                    drop["色卡核对不过 style-"] += 1
                    continue
                if to_items(e) == to_items(d) and rng.random() < 0.85:   # 本来就没有的东西“别加”，答案和没说一样，学多了会当耳旁风
                    continue
                q = rng.choice(["{}", "{}的感觉", "调成{}", "要{}"]).format(w) + rng.choice(but) + rng.choice(ktext[k])
                put(q, f"{st_.name}，{KEEP[k][0]}", to_items({a: b for a, b in e.items() if b}), src="style-")
            for _ in range(8):
                key = rng.choice(keys)
                c = [z for z in bank[key] if len(z[0]) <= 9 and z[1]["form"] == "想要" and z[1]["a"] not in ("mono", "hi_tone", "sh_tone")]
                if c:
                    z = rng.choice(c)
                    e = fit(add(dict(d), move_params([z[1]])), [], [])
                    if e:
                        put(f"{w}{rng.choice(['，', '，再', '，然后'])}{z[0]}", f"{st_.name}，{nm(z[1])}", to_items(e), src="style+")
    # 意境
    sigs = Counter()
    style_words = [w for st_ in effects.STYLES for w in st_.words if len(w) >= 2]
    for r in mt + lt:                                             # 风格名（第五版）和意境一样处理
        if any(w in r["mood"] for w in style_words):              # 有固定配方的风格不从意境里学，免得两边打架
            drop["意境里的风格词"] += 1
            continue
        d = mood_params(r)
        m = probe.measure(to_params(d)) if d else None
        if not m or not probe.moved(m) or not probe.sane(m):
            drop["意境没有可见变化"] += 1
            continue
        sig = tuple(sorted((k, v > 0) for k, v in d.items()))
        sigs[sig] += 1
        if sigs[sig] > 10:
            drop["意境参数组合太多"] += 1
            continue
        its = to_items(d)
        for s in rng.sample(r["s"], min(3, len(r["s"]))):
            put(s, "按这种感觉调整体色调", its, st=rand_stats(rng) if rng.random() < 0.2 else None, src="mood", mood=True)
        put(rng.choice(["{}", "{}的感觉", "想要{}那种氛围", "看起来{}一点", "有点{}", "像{}一样"] if len(r["mood"]) <= 4 else
                       ["{}", "{}的感觉", "想要{}那种氛围", "像{}"]).format(r["mood"]), "按这种感觉调整体色调", its, src="mood", mood=True)
        ks, n_ex = list(exc), 0                                   # 例外只挑真的会改变参数的，最多两条
        rng.shuffle(ks)
        for k in ks:
            if n_ex >= 2:
                break
            if KEEP[k][2] & {"skin"} and not any(x.startswith("hsl:") or x in ("temp", "tint", "saturation", "vibrance") for x in d):
                continue
            e = fit(d, [k], [])
            if e and to_items(e) != its:
                n_ex += 1
                w = rng.choice(["{}的感觉", "{}", "要{}", "调成{}那样", "{}一点"]).format(r["mood"])
                t = rng.choice(ktext[k])
                put(w + rng.choice(but) + t if rng.random() < 0.8 else t + "，" + w, "按这种感觉调整体色调，" + KEEP[k][0],
                    to_items({a: b for a, b in e.items() if b}), src="mood-", mood=True)
        if rng.random() < 0.5:                                    # 意境 + 再加一件事（方向和意境打架的不要）
            key = rng.choice(keys)
            c = [z for z in bank[key] if len(z[0]) <= 9 and z[1]["form"] == "想要" and z[1]["a"] not in ("mono", "hi_tone", "sh_tone")]
            if c:
                z = rng.choice(c)
                mp = move_params([z[1]])
                if not any(isinstance(v, (int, float)) and isinstance(d.get(a), (int, float)) and v * d[a] < 0 for a, v in mp.items()):
                    e = fit(add(dict(d), mp), [], toks([z[1]]))
                    if e:
                        put(f"{r['mood']}{rng.choice(['，', '，再', '，然后', '，还要', '，顺便'])}{z[0]}", f"按这种感觉调整体色调，{nm(z[1])}",
                            to_items({a: b for a, b in e.items() if b}), src="mood+", mood=True)
    # 局部 / 非调色
    n_local = Counter()
    for r in loc:
        _d, f, steps = LOCAL_KINDS[r["kind"]]
        for s in r["s"]:
            if LOCAL_CUE.search(s) and n_local[r["kind"]] < 90:
                n_local[r["kind"]] += 1
                put(s, "要先选出那一部分再调", [], f, steps, src="local")
    chat_old = [json.loads(x) for x in (OLD / "5_chat.jsonl").read_text(encoding="utf-8").splitlines()] if (OLD / "5_chat.jsonl").exists() else []
    for r in cht + rng.sample(chat_old, min(6, len(chat_old))):
        for s in r["s"]:
            put(s, "我只负责影匣的调色和功能", [], src="none")
    asks = ["{}在哪", "怎么用{}", "{}怎么弄", "哪里可以{}", "{}的快捷键是什么", "找不到{}"]
    for f in FEATURES:
        for k in rng.sample(sorted(f.keys), min(2, len(f.keys))):
            put(rng.choice(asks).format(k), "这是功能问题", [], [f.id], src="none")
    # 直接报数值
    cn = {k: ("色调" if k == "tint" else "清晰度" if k == "clarity" else adjust.SLIDERS[k][0]) for k in adjust.SLIDERS}
    for k in ("exposure", "contrast", "highlights", "shadows", "whites", "blacks", "temp", "tint", "vibrance", "saturation", "clarity", "sharpen",
              "denoise", "vignette", "grain", "fade"):
        for _ in range(14):
            pos = k in ("sharpen", "denoise", "grain", "fade") or rng.random() < 0.5
            v = rng.choice([0.2, 0.3, 0.5, 0.6, 0.8, 1.0]) if k == "exposure" else rng.choice([5, 8, 10, 12, 15, 20, 25, 30, 35, 40, 45, 60])
            t = rng.choice(["{n}加{v}", "{n}+{v}", "{n} +{v}", "{n}调高{v}", "{n}提高 {v}"] if pos else ["{n}减{v}", "{n}-{v}", "{n}降{v}", "{n}调低 {v}"])
            if rng.random() < 0.3:
                t = rng.choice(["{n}设成{s}{v}", "{n}调到 {s}{v}", "把{n}改成{s}{v}"])
            x = v if pos else -v
            put(t.format(n=cn[k], v=v, s="" if pos else "-"), f"{cn[k]} {x:+g}", to_items({k: x}), src="number")
    # 含糊的求助：有照片就按诊断结果，没有照片不瞎调。照片只用柯达里不参加评分的那 12 张
    import run as run_mod
    from PIL import Image
    ims = []
    for p in sorted((ROOT / "userdata" / "retouch_eval" / "kodak").iterdir())[1::2]:
        im = Image.open(p).convert("RGB")
        im.thumbnail((400, 400))
        ims.append(np.asarray(im, np.float32) / 255)
    qs = [s for r in vag for s in r["s"] if similarity(normalize(s), normalize(run_mod.REPAIR_Q)) < 0.7]
    for s in qs:
        put(s, "先在修图里打开照片，我看了直方图再给参数", [], ["open_studio"], src="repair")
    for i in range(90):
        img = rng.choice(ims)
        dg = rng.choice([{}, {"exposure": rng.uniform(-1.6, -0.5)}, {"exposure": rng.uniform(-1.6, -0.5)}, {"exposure": rng.uniform(0.4, 1.1)},
                         {"temp": rng.uniform(-60, 60)}, {"contrast": -rng.uniform(20, 50), "fade": rng.uniform(10, 40)}, {"saturation": -rng.uniform(30, 65)}])
        st = analyze(run_mod.degrade(img, dg))
        data.append(sample(rng.choice(qs), "按照片的直方图来修", [], ["open_studio"], st=st, src="repair"))

    if len(data) < 4000:
        raise SystemExit(f"训练数据只有 {len(data)} 条，停止（不往下训练）")
    rng.shuffle(data)
    print("拼接里带提醒的", sum(x["src"] == "compose" and any(t in x["q"] for v in ktext.values() for t in v) for x in data), flush=True)
    cap, cnt, kept = {"style-": 900, "style+": 650, "style": 450, "none": 520, "mood+": 700}, Counter(), []
    for x in data:
        cnt[x["src"]] += 1
        if cnt[x["src"]] <= cap.get(x["src"], 10 ** 9):
            kept.append(x)
    data = kept
    (OUT / "train.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in data) + "\n", encoding="utf-8")
    print("训练数据", len(data), dict(Counter(x["src"] for x in data)), "丢掉", dict(drop), f"{(time.time() - t0) / 60:.0f} 分钟", flush=True)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(float(sys.argv[1]) if len(sys.argv) > 1 else 90)
