"""跑修图理解测评。

  python tools/retouch_eval/run.py local                                  影匣本地助手（不用模型）
  python tools/retouch_eval/run.py llm --model <名字> [--prompt full|short] [--base http://127.0.0.1:1234/v1]
  python tools/retouch_eval/run.py app [--model retouch-2b-v4]               影匣「本机调色模型」的真实路径（LM Studio 里的 GGUF）
  python tools/retouch_eval/run.py report                                 汇总已有结果

llm 只允许连本机地址（测评不往外发东西）。结果写到 userdata/retouch_eval/<名字>.jsonl，可以中断续跑。
看图的修复题（repair）需要 --photos <文件夹>：把好照片弄坏（欠曝、偏色、发灰…），让模型修回来，按离原图多近计分。
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import sys
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]

import numpy as np  # noqa: E402

import items as items_mod  # noqa: E402
import probe  # noqa: E402
from photocrate.assist import llm  # noqa: E402
from photocrate.assist.engine import Assistant  # noqa: E402
from photocrate.assist.photo import analyze  # noqa: E402
from photocrate.edit import adjust  # noqa: E402

OUT = ROOT / "userdata" / "retouch_eval"
LOCAL_FEATURES = {"mask", "select_subject", "select_portrait", "color_range", "feather", "lasso", "portrait_blur", "lensblur",
                  "remove_background", "select_mask", "sky", "heal", "content_fill", "clone", "object_tool", "dodge_burn"}
LOCAL_WORDS = ("选区", "蒙版", "选择主体", "选择人像", "对象选择", "套索", "色彩范围", "反选", "天空替换", "人像虚化", "内容识别",
               "修复画笔", "减淡")

SHORT = """你是修图软件的调色模块。把用户的要求变成滑块的最终值，只输出 JSON：
{"reply":"一句话","features":[],"params":[{"key":"滑块","value":数值,"why":"几个字"}],"steps":[]}
规则：
- 只列需要改的滑块，通常 2–6 个。幅度要自然：一般要求用 10–30（曝光 0.2–0.6），“稍微”减半，“很 / 狠狠”加倍。
- “太 X / 有点 X / 发 X / 偏 X”是在抱怨，要往反方向调；“想要 X / X 一点”才是往 X 调。
- 说到肤色、天空、草这类，只动对应的 hsl（肤色=orange，天空=blue，草=green），不动色温。
- 意境、比喻先想它的明暗、冷暖、浓淡、软硬，再给数值。
- 只针对画面里某个东西、滑块做不到的（某个人、背景、去掉杂物）：params 留空，features 填 "select_subject" 或 "mask"，steps 写做法。
- 不是调色要求（问功能在哪、闲聊）：params 留空。
滑块：
"""
SHOTS = [("这张欠曝得厉害，救一下", {"reply": "提亮整体并打开暗部", "features": [], "params": [
            {"key": "exposure", "value": 0.8, "why": "提亮"}, {"key": "shadows", "value": 25, "why": "开暗部"}], "steps": []}),
         ("嘴唇颜色发紫", {"reply": "紫色往红推", "features": [], "params": [
             {"key": "hsl:purple:hue", "value": 30, "why": "往红"}, {"key": "hsl:purple:sat", "value": -15, "why": "减紫"}], "steps": []}),
         ("像沙漠正午一样", {"reply": "强光、偏黄、高反差", "features": [], "params": [
             {"key": "exposure", "value": 0.25, "why": "强光"}, {"key": "contrast", "value": 18, "why": "硬光"},
             {"key": "temp", "value": 18, "why": "沙黄"}, {"key": "vibrance", "value": -8, "why": "晒褪色"}], "steps": []}),
         ("只让车更亮", {"reply": "要先选出车", "features": ["object_tool", "mask"], "params": [], "steps": ["用对象选择点一下车", "新建调整图层提亮曝光"]}),
         ("图层怎么合并", {"reply": "这是功能问题", "features": [], "params": [], "steps": []})]


# ---------------------------------------------------------------------------
# 看图修复题
# ---------------------------------------------------------------------------

DEGRADE = [("欠曝", {"exposure": -1.1}), ("过亮", {"exposure": 0.8}), ("偏黄", {"temp": 38}), ("偏蓝", {"temp": -38}),
           ("偏绿", {"tint": -30}), ("发灰", {"contrast": -38, "fade": 30}), ("寡淡", {"saturation": -50}),
           ("欠曝偏黄", {"exposure": -0.8, "temp": 30})]
REPAIR_Q = "这张照片看着不对，帮我调正常"


def load_photos(folder: str, n: int = 12) -> list[tuple[str, np.ndarray]]:
    from PIL import Image
    fs = sorted(p for p in Path(folder).iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"))
    step = max(1, len(fs) // n)
    out = []
    for p in fs[::step][:n]:
        im = Image.open(p).convert("RGB")
        im.thumbnail((640, 640))
        out.append((p.stem, np.asarray(im, np.float32) / 255))
    return out


def develop(img, p):
    return adjust.develop(img, adjust.normalize(p), adjust.RenderCtx(1.0, img.shape[1], img.shape[0]))


def degrade(img, d):
    p = adjust.default_params()
    p.update(d)
    x = develop(img, p)
    return np.round(x * 255).astype(np.uint8).astype(np.float32) / 255


def de(a, b) -> float:
    """平均色差（ΔE76），缩小后比，不管细节。"""
    import cv2
    s = lambda x: cv2.resize(x, (x.shape[1] // 4, x.shape[0] // 4), interpolation=cv2.INTER_AREA)  # noqa: E731
    return float(np.linalg.norm(probe.lab(s(a)) - probe.lab(s(b)), axis=-1).mean())


def jpeg(img, side=448) -> bytes:
    from PIL import Image
    im = Image.fromarray(np.round(img * 255).astype(np.uint8))
    im.thumbnail((side, side))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=88)
    return b.getvalue()


# ---------------------------------------------------------------------------
# 被测对象
# ---------------------------------------------------------------------------

class Local:
    name = "local"

    def ask(self, q, stats=None, image=None):
        a = Assistant().ask(q, stats, 1)
        steps = [s for r in a.recipes for s in r.steps]
        return a, steps


class App:
    """影匣里「本机调色模型」的真实调用路径：本地助手先答，再按 llm.ask 的规则问 LM Studio 里的 GGUF。"""

    def __init__(self, base, model):
        self.cfg = dict(llm.DEFAULT_CONFIG, provider="retouch", models={"retouch": model}, base_urls={"retouch": base})
        self.engine = Assistant()

    def ask(self, q, stats=None, image=None):
        local = self.engine.ask(q, stats, 1)
        a = llm.ask(self.cfg, "", q, local, stats, 1)
        return a, [s for r in a.recipes for s in r.steps] + [a.intro]


class Chat:
    """OpenAI 兼容接口，只允许本机。"""

    def __init__(self, base, model, prompt, extra=None, timeout=180):
        if urllib.parse.urlsplit(base).hostname not in ("127.0.0.1", "localhost", "::1"):
            raise SystemExit("测评只连本机地址。")
        self.base, self.model, self.timeout, self.extra = base.rstrip("/"), model, timeout, extra or {}
        self.system = llm.system_prompt() if prompt == "full" else SHORT + llm._sliders()
        self.shots = prompt == "short"

    def ask(self, q, stats=None, image=None):
        user = llm.user_prompt(q, None, stats, 1, (), image is not None) if not self.shots else self._short_user(q, stats, image)
        content = user if image is None else [
            {"type": "text", "text": user},
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(image).decode()}}]
        msgs = [{"role": "system", "content": self.system}]
        if self.shots:
            for u, a in SHOTS:
                msgs += [{"role": "user", "content": "要求：" + u},
                         {"role": "assistant", "content": json.dumps(a, ensure_ascii=False)}]
        msgs.append({"role": "user", "content": content})
        body = {"model": self.model, "messages": msgs, "temperature": 0, "max_tokens": 1500,
                "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "schema": llm.schema(), "strict": True}},
                "chat_template_kwargs": {"enable_thinking": False}, "reasoning_effort": "none", **self.extra}
        req = urllib.request.Request(self.base + "/chat/completions", json.dumps(body).encode(),
                                     {"Content-Type": "application/json", "Authorization": "Bearer local"})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            d = json.load(r)
        msg = d["choices"][0]["message"]
        text = msg.get("content") or msg.get("reasoning_content") or ""      # LM Studio 把会思考的模型的 JSON 放在后者
        if "</think>" in text:
            text = text.split("</think>")[-1]
        a = llm.ground(llm.parse_json(text), self.model)
        return a, [s for r in a.recipes for s in r.steps] + [a.intro]

    @staticmethod
    def _short_user(q, st, image):
        s = ""
        if st is not None:
            s = (f"照片统计：平均亮度 {st.mean:.0%}，最暗 1% {st.p1:.0%}，最亮 99% {st.p99:.0%}，近白 {st.hi_clip:.1%}，"
                 f"近黑 {st.lo_clip:.1%}，饱和度 {st.sat:.0%}，灰平衡估计 色温 {st.temp_fix:+.0f} 色调 {st.tint_fix:+.0f}\n")
        return s + ("附带照片缩略图。\n" if image else "") + "要求：" + q


# ---------------------------------------------------------------------------

def grade_text(exp, a, steps) -> tuple[bool, dict]:
    changed = a.plan is not None
    if exp == ["NONE"]:
        return not changed, {}
    if exp == ["LOCAL"]:
        ids = {f.id for f in a.features}
        ok = bool(ids & LOCAL_FEATURES) or any(w in s for s in steps for w in LOCAL_WORDS)
        # 只会整张一起调（给了参数却没有任何局部做法）算错
        return ok, {"features": sorted(ids), "global_params": changed}
    if not changed:
        return False, {"empty": True}
    m = probe.measure(a.plan.params)
    fails = [t for t in exp if not probe.check(t, m)]
    if not probe.moved(m):
        fails.append("几乎没变")
    return not fails and probe.sane(m), {"fails": fails, "insane": not probe.sane(m)}


def run(sut, name: str, photos: str | None, vision: bool, which: str = "dev"):
    if which != "dev":                                            # 留出题的结果单独存，不和开发集混在一起
        name = f"{which}-{name}"
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{name}.jsonl"
    done = set()
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            done.add(json.loads(line)["id"])
    jobs = [(f"t{i}", c, q, e, None) for i, (c, q, e) in enumerate(items_mod.load(which))]
    with path.open("a", encoding="utf-8") as fh:
        def put(rec):
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fh.flush()

        def call(q, stats=None, image=None):
            t = time.time()
            try:
                a, steps = sut.ask(q, stats, image)
                return a, steps, None, time.time() - t
            except Exception as e:                                # 单题失败不影响其余题
                return None, [], f"{type(e).__name__}: {e}"[:300], time.time() - t

        for jid, cat, q, exp, _ in jobs:
            if jid in done:
                continue
            a, steps, err, sec = call(q)
            ok, info = (False, {"error": err}) if err else grade_text(exp, a, steps)
            vals = {l.key + ("/" + l.label if l.key.startswith("hsl") else ""): l.value for l in a.plan.lines} if a and a.plan else {}
            put({"id": jid, "cat": cat, "q": q, "exp": exp, "ok": ok, "sec": round(sec, 2), "vals": vals, **info})
            print("✓" if ok else "✗", cat, q, vals, info, flush=True)
        for pname, img in (load_photos(photos) if photos else []):
            for dname, d in DEGRADE:
                jid = f"r:{pname}:{dname}"
                if jid in done:
                    continue
                bad = degrade(img, d)
                before = de(bad, img)
                a, _s, err, sec = call("这张照片怎么修" if isinstance(sut, Local) else REPAIR_Q, analyze(bad), jpeg(bad) if vision else None)
                after = de(develop(bad, a.plan.params), img) if a and a.plan else before
                gain = 1 - after / before
                put({"id": jid, "cat": "修复", "q": dname, "ok": gain > 0.25, "gain": round(gain, 3), "before": round(before, 2),
                     "after": round(after, 2), "sec": round(sec, 2), "error": err,
                     "vals": {l.key: l.value for l in a.plan.lines} if a and a.plan else {}})
                print(f"{gain:+.0%}", pname, dname, flush=True)
    report([name])


def report(names=None):
    files = [OUT / f"{n}.jsonl" for n in names] if names else sorted(OUT.glob("*.jsonl"))
    for f in files:
        rec = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()]
        by = defaultdict(list)
        for r in rec:
            by[r["cat"]].append(r)
        txt = [r for r in rec if r["cat"] != "修复"]
        print(f"\n== {f.stem}：{sum(r['ok'] for r in txt)}/{len(txt)} = {np.mean([r['ok'] for r in txt]):.0%}"
              f"，每题中位 {np.median([r['sec'] for r in txt]):.2f}s，出错 {sum(bool(r.get('error')) for r in rec)}")
        for c, rs in by.items():
            if c == "修复":
                g = [r["gain"] for r in rs]
                print(f"  修复   平均改善 {np.mean(g):+.0%}，中位 {np.median(g):+.0%}，变得更糟 {np.mean([x < -0.02 for x in g]):.0%}（{len(g)} 题）")
            else:
                print(f"  {c:<4} {sum(r['ok'] for r in rs):>3}/{len(rs)}  {np.mean([r['ok'] for r in rs]):.0%}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=("local", "llm", "app", "report"))
    ap.add_argument("--model", default="")
    ap.add_argument("--name", default="")
    ap.add_argument("--prompt", default="short", choices=("short", "full"))
    ap.add_argument("--base", default="http://127.0.0.1:1234/v1")
    ap.add_argument("--photos", default="")
    ap.add_argument("--set", default="dev", choices=("dev", "heldout", "heldout2", "heldout3", "heldout4"))
    ap.add_argument("--vision", action="store_true", help="修复题附带缩略图")
    a = ap.parse_args()
    if a.what == "report":
        report()
    elif a.what == "local":
        run(Local(), a.name or "local", a.photos or None, False, a.set)
    elif a.what == "app":
        run(App(a.base, a.model or "retouch-2b-v4"), a.name or "app-" + (a.model or "retouch-2b-v4"), a.photos or None, False, a.set)
    else:
        nm = a.name or (a.model.replace("/", "_") + "-" + a.prompt + ("-vision" if a.vision else ""))
        run(Chat(a.base, a.model, a.prompt), nm, a.photos or None, a.vision, a.set)
