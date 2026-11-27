"""LoRA 微调，再用同一套测评题评分（transformers 直接推理，不经过 GGUF）。

  train.py train --out <目录> [--limit N] [--epochs E] [--resume]   中途停了加 --resume 从 <目录>/ckpt 接着训
  train.py eval  --name <名字> [--adapter <目录>]
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
import time
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]
W = ROOT / "userdata" / "retouch_train"
BASE = str(W / "Qwen3.5-2B")                                     # --base 可换


def load(adapter=None):
    from transformers import AutoModelForImageTextToText, AutoTokenizer
    tok = AutoTokenizer.from_pretrained(BASE)
    m = AutoModelForImageTextToText.from_pretrained(BASE, dtype=torch.bfloat16).to("cuda")
    if adapter:
        from peft import PeftModel
        m = PeftModel.from_pretrained(m, adapter)
    return tok, m


def prompt(tok, msgs):
    return tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False)


def train(a):
    from peft import LoraConfig, get_peft_model
    tok, m = load()
    names = [n for n, x in m.named_modules() if isinstance(x, torch.nn.Linear) and "visual" not in n and "lm_head" not in n]
    print("LoRA 层", len(names), sorted({n.split(".")[-1] for n in names}), flush=True)
    if a.ckpt:                                                    # 参考实现的线性注意力很吃显存，用重算换显存
        m.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
        m.enable_input_require_grads()
        m.config.use_cache = False
    m = get_peft_model(m, LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, target_modules=names))
    m.print_trainable_parameters()
    data = [json.loads(x) for x in (W / "data" / f"{a.data}.jsonl").read_text(encoding="utf-8").splitlines()]
    random.Random(a.seed).shuffle(data)
    random.seed(a.seed)
    torch.manual_seed(a.seed)
    if a.limit:
        data = data[:a.limit]
    rows = []
    for d in data:
        p = tok(prompt(tok, d["messages"][:-1]), add_special_tokens=False)["input_ids"]
        t = tok(d["messages"][-1]["content"] + "<|im_end|>\n", add_special_tokens=False)["input_ids"]
        if len(p) + len(t) <= 700:
            rows.append((p, t))
    nval = min(300, max(8, len(rows) // 20))
    val, rows = rows[:nval], rows[nval:]
    print("训练", len(rows), "验证", len(val), "平均长度", round(sum(len(p) + len(t) for p, t in rows) / len(rows)), flush=True)
    pad = tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id

    def batch(bs):
        n = max(len(p) + len(t) for p, t in bs)
        ids = torch.full((len(bs), n), pad)
        lab = torch.full((len(bs), n), -100)
        att = torch.zeros((len(bs), n), dtype=torch.long)
        for i, (p, t) in enumerate(bs):
            k = len(p) + len(t)
            ids[i, :k] = torch.tensor(p + t)
            lab[i, len(p):k] = torch.tensor(t)
            att[i, :k] = 1
        return {k: v.cuda() for k, v in (("input_ids", ids), ("labels", lab), ("attention_mask", att))}

    def evaluate():
        m.eval()
        with torch.no_grad():
            x = [m(**batch(val[i:i + 2 * a.batch])).loss.item() for i in range(0, len(val), 2 * a.batch)]
        m.train()
        return sum(x) / len(x)

    B = a.batch
    total = math.ceil(math.ceil(len(rows) / B) * a.epochs / a.accum)
    ps = [p for p in m.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(ps, lr=2e-4, weight_decay=0.01)
    warm = max(10, total // 20)

    def lr(s):
        return min(1, (s + 1) / warm) * (0.05 + 0.95 * 0.5 * (1 + math.cos(math.pi * min(1, s / total))))
    sch = torch.optim.lr_scheduler.LambdaLR(opt, lr)
    plan = []                                                     # 每轮的批次顺序先排好，续训时才能接上同一个位置
    for ep in range(a.epochs):
        order = sorted(range(len(rows)), key=lambda i: len(rows[i][0]) + len(rows[i][1]) + random.random() * 40)
        bs = [order[i:i + B] for i in range(0, len(order), B)]
        random.shuffle(bs)
        plan.append(bs)
    ck = Path(a.out) / "ckpt"
    step, micro, acc, start = 0, 0, [], (0, 0)
    if a.resume and (ck / "state.pt").exists():
        st = torch.load(ck / "state.pt", map_location="cpu", weights_only=False)
        named = dict(m.named_parameters())
        with torch.no_grad():
            for n, v in st["weights"].items():
                named[n].copy_(v)
        opt.load_state_dict(st["opt"])
        sch.load_state_dict(st["sch"])
        torch.set_rng_state(st["rng"])
        torch.cuda.set_rng_state(st["cuda_rng"])
        step, micro, acc, start = st["step"], st["micro"], st["acc"], st["pos"]
        print(f"从第 {step} 步接着训（第 {start[0] + 1} 轮第 {start[1]} 批）", flush=True)
        del st
    else:
        print("初始验证损失", round(evaluate(), 4), flush=True)
    m.train()                                                     # 不在训练模式时重算和丢弃都不生效（续训跳过了 evaluate）
    step0, t0 = step, time.time()

    def save_ckpt(pos):
        tmp = ck.with_name("ckpt.tmp")
        tmp.mkdir(parents=True, exist_ok=True)
        torch.save({"weights": {n: p.detach().cpu() for n, p in m.named_parameters() if p.requires_grad},
                    "opt": opt.state_dict(), "sch": sch.state_dict(), "rng": torch.get_rng_state(),
                    "cuda_rng": torch.cuda.get_rng_state(), "step": step, "micro": micro, "acc": acc[-100:], "pos": pos},
                   tmp / "state.pt")
        if ck.exists():
            (ck / "state.pt").unlink()
            ck.rmdir()
        tmp.rename(ck)

    for ep in range(start[0], a.epochs):
        bs = plan[ep]
        for bi in range(start[1] if ep == start[0] else 0, len(bs)):
            b = bs[bi]
            loss = m(**batch([rows[i] for i in b])).loss
            if not torch.isfinite(loss):
                raise SystemExit(f"损失不是有限数，第 {step} 步")
            (loss / a.accum).backward()
            acc.append(loss.item())
            micro += 1
            if micro % a.accum:
                continue
            torch.nn.utils.clip_grad_norm_(ps, 1.0)
            opt.step()
            sch.step()
            opt.zero_grad(set_to_none=True)
            step += 1
            if step in (1, 5, 10) or step % 50 == 0:
                el = time.time() - t0
                print(f"步 {step}/{total} 损失 {sum(acc[-100:]) / len(acc[-100:]):.4f} 用时 {el / 60:.1f} 分 剩余 {el / (step - step0) * (total - step) / 60:.0f} 分 "
                      f"显存 {torch.cuda.max_memory_allocated() / 2**30:.1f}G", flush=True)
            if a.save_every and step % a.save_every == 0 and micro % a.accum == 0:
                save_ckpt((ep, bi + 1))
        print(f"第 {ep + 1} 轮 验证损失 {evaluate():.4f}", flush=True)
        m.save_pretrained(a.out)
        save_ckpt((ep + 1, 0))
    print("TRAIN_DONE", a.out, flush=True)


class HF:
    def __init__(self, adapter, fewshot=False):
        self.tok, self.m = load(adapter)
        self.m.eval()
        import gen_data
        self.gd, self.fewshot = gen_data, fewshot

    def ask(self, q, stats=None, image=None):
        from photocrate.assist import llm
        msgs = [{"role": "system", "content": self.gd.SYSTEM}, {"role": "user", "content": self.gd.user_text(q, stats)}]
        if self.fewshot:
            import run
            msgs = [{"role": "system", "content": run.SHORT + llm._sliders()}]
            for u, x in run.SHOTS:
                msgs += [{"role": "user", "content": "要求：" + u}, {"role": "assistant", "content": json.dumps(x, ensure_ascii=False)}]
            msgs.append({"role": "user", "content": self.gd.user_text(q, stats)})
        ids = self.tok(prompt(self.tok, msgs), add_special_tokens=False, return_tensors="pt").to("cuda")
        with torch.no_grad():
            o = self.m.generate(**ids, max_new_tokens=400, do_sample=False, eos_token_id=self.tok.convert_tokens_to_ids("<|im_end|>"))
        t = self.tok.decode(o[0, ids["input_ids"].shape[1]:], skip_special_tokens=True)
        a = llm.ground(llm.parse_json(t.split("</think>")[-1]), "trained")
        return a, [s for r in a.recipes for s in r.steps] + [a.intro]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=("train", "eval"))
    ap.add_argument("--out", default="")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--epochs", type=int, default=2)
    ap.add_argument("--batch", type=int, default=4)
    ap.add_argument("--accum", type=int, default=1, help="攒几批再更新一次（4B 一次放不下 4 条）")
    ap.add_argument("--ckpt", action="store_true", default=True)
    ap.add_argument("--name", default="")
    ap.add_argument("--adapter", default="")
    ap.add_argument("--set", default="dev", choices=("dev", "heldout", "heldout2", "heldout3", "heldout4"))
    ap.add_argument("--base", default=BASE)
    ap.add_argument("--no-repair", action="store_true")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--save-every", type=int, default=250, help="每多少步存一次续训用的检查点，0 不存")
    ap.add_argument("--resume", action="store_true", help="从 <out>/ckpt 接着训")
    ap.add_argument("--data", default="train")
    ap.add_argument("--fewshot", action="store_true", help="不训练，用 run.SHORT 的长提示词和例子（和训练过的同精度对比）")
    a = ap.parse_args()
    BASE = a.base
    if a.what == "train":
        train(a)
    else:
        import run
        photos = str(ROOT / "userdata" / "retouch_eval" / "kodak") if a.set == "dev" and not a.no_repair else None
        run.run(HF(a.adapter or None, a.fewshot), a.name, photos, False, a.set)
