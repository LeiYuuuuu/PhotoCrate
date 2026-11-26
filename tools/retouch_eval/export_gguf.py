"""把训练好的 LoRA 合并进底模，转成 LM Studio 能加载的 GGUF（影匣「本机调色模型」用）。

  export_gguf.py <适配器目录> <输出.gguf> [--base 底模目录] [--llama llama.cpp 目录] [--outtype q8_0]

需要 llama.cpp 仓库里的 convert_hf_to_gguf.py、conversion/、gguf-py/（只取这几样即可，不用编译）。
新版转换脚本会把 Qwen3.5 线性注意力层的 attn_qkv + attn_gate、ssm_beta + ssm_alpha 各合成一个张量，
LM Studio 2026-11 的运行时还不认（报 missing tensor 'blk.0.ssm_beta.weight'），这里关掉合并，按分开的老写法输出；
还会多写一个 MTP（多 token 预测）层（block_count 24 → 25，报 missing tensor blk.24…），加 --no-mtp 不写。
在训练用的 venv 里运行（要 torch、transformers、peft）。
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
W = ROOT / "userdata" / "retouch_train"


def merge(base: Path, adapter: Path, out: Path) -> None:
    import torch
    from peft import PeftModel
    from transformers import AutoModelForImageTextToText, AutoProcessor, AutoTokenizer
    m = AutoModelForImageTextToText.from_pretrained(base, dtype=torch.bfloat16)
    m = PeftModel.from_pretrained(m, adapter).merge_and_unload()
    m.save_pretrained(out, safe_serialization=True)
    AutoTokenizer.from_pretrained(base).save_pretrained(out)
    try:
        AutoProcessor.from_pretrained(base).save_pretrained(out)
    except Exception as e:                                        # 只转文字部分，处理器缺了不要紧
        print("处理器没有保存：", e)
    for f in base.iterdir():                                      # 模板、许可证等小文件带上；分片索引不要（合并后是单个文件）
        if f.is_file() and f.suffix in (".json", ".jinja", ".txt", "") and f.name != "model.safetensors.index.json" \
                and not (out / f.name).exists():
            shutil.copy(f, out / f.name)


def convert(llama: Path, src: Path, out: Path, outtype: str) -> None:
    sys.path[:0] = [str(llama), str(llama / "gguf-py")]
    import conversion.qwen as q
    q.Qwen3_5TextModel._SHARED_INPUT_MERGES = ()
    import convert_hf_to_gguf
    sys.argv = ["convert_hf_to_gguf.py", str(src), "--outtype", outtype, "--outfile", str(out), "--no-mtp"]
    convert_hf_to_gguf.main()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("adapter")
    ap.add_argument("out")
    ap.add_argument("--base", default=str(W / "Qwen3.5-2B"))
    ap.add_argument("--llama", default=str(W / "llama.cpp"))
    ap.add_argument("--outtype", default="q8_0")
    a = ap.parse_args()
    merged = Path(a.adapter).with_name(Path(a.adapter).name + "-merged")
    if not (merged / "model.safetensors").exists():
        merged.mkdir(parents=True, exist_ok=True)
        merge(Path(a.base), Path(a.adapter), merged)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    convert(Path(a.llama), merged, Path(a.out), a.outtype)
    print("GGUF_DONE", a.out)
