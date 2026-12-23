"""Train a per-language text recogniser (CTC) and export it in RapidOCR's format.

Run in Colab, after cloning the repo and installing fonts (see the Colab steps):
  python3 backend/tools/train_recogniser.py --lang en --steps 40 --ckpt-dir /content/drive/MyDrive/reccord_ckpt
Writes backend/models/ocr/<lang>/rec.onnx and keys.txt. keys.txt lists the language's characters only,
in index order, with no blank: RapidOCR's loader adds the blank as class 0.
"""
from __future__ import annotations

import argparse
import glob
import importlib.util
import os
import pathlib
import random
import unicodedata

import numpy as np
import torch
import torch.nn as nn
from PIL import Image, ImageDraw, ImageFilter, ImageFont

BACKEND = pathlib.Path(__file__).resolve().parents[1]
H, W = 48, 480
MEAN, STD = 0.5, 0.5  # matched to RapidOCR's preprocessing; the Colab step prints the lines to confirm
DIGITS_AND_PUNCT = " .,;:!?()-/&%@#$*+=<>0123456789"


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, BACKEND / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


boards = _load("boards", "app/core/boards.py")
rart = _load("ruid_artifacts", "app/core/ruid_artifacts.py")


def language_chars(lang):
    default = [l for l in (BACKEND / "models/ocr/default/keys.txt").read_text(encoding="utf-8").split("\n") if l != ""]
    if lang == "default":
        return default
    wanted = set(DIGITS_AND_PUNCT)
    for code, spec in boards.BOARDS:
        if code == lang:
            wanted |= {t for t in spec.split() if len(t) == 1}
    for code, pairs in boards.EXT_INDEX.items():
        if code == lang:
            wanted |= {t for t, _ in pairs if len(t) == 1}
    wanted = {unicodedata.normalize("NFC", c) for c in wanted}
    return [c for c in default if c in wanted]


def font_coverage(chars):
    from fontTools.ttLib import TTFont
    out = {}
    for path in sorted(glob.glob("/usr/share/fonts/**/*.[to]tf", recursive=True)):
        try:
            cmap = TTFont(path, lazy=True).getBestCmap() or {}
        except Exception:
            continue
        covered = {c for c in chars if ord(c) in cmap}
        if covered:
            out[path] = covered
    return out


_FONTS = {}


def _font(path, size):
    if (path, size) not in _FONTS:
        _FONTS[(path, size)] = ImageFont.truetype(path, size)
    return _FONTS[(path, size)]


def pick_pair(pal):
    while True:
        bg, fg = random.choice(pal), random.choice(pal)
        if bg != fg and rart.contrast(tuple(bg), tuple(fg)) >= 4.5:
            return tuple(bg), tuple(fg)


def render(text, path, bg, fg):
    size = random.randint(24, 40)
    font = _font(path, size)
    img = Image.new("RGB", (int(font.getlength(text)) + 24, int(size * 1.8)), bg)
    ImageDraw.Draw(img).text((12, int(size * 0.3)), text, font=font, fill=fg)
    if random.random() < 0.5:
        img = img.rotate(random.uniform(-3, 3), resample=Image.BICUBIC, fillcolor=bg)
    if random.random() < 0.3:
        img = img.filter(ImageFilter.GaussianBlur(random.uniform(0.3, 1.2)))
    ratio = min(H / img.height, W / img.width)
    nw, nh = max(1, int(img.width * ratio)), max(1, int(img.height * ratio))
    img = img.resize((nw, nh), Image.BICUBIC)
    canvas = Image.new("RGB", (W, H), bg)
    canvas.paste(img, (0, (H - nh) // 2))
    arr = np.asarray(canvas, dtype=np.float32)
    arr += np.random.normal(0, random.uniform(0, 6), arr.shape).astype(np.float32)
    arr = np.clip(arr, 0, 255) / 255.0
    return ((arr - MEAN) / STD).transpose(2, 0, 1)


def batch(n, fonts, index, pal):
    xs, tgt, tlens = [], [], []
    paths = list(fonts)
    while len(xs) < n:
        path = random.choice(paths)
        covered = sorted(fonts[path])
        text = "".join(random.choice(covered) for _ in range(random.randint(1, 10)))
        bg, fg = pick_pair(pal)
        xs.append(render(text, path, bg, fg))
        ids = [index[c] for c in text]
        tgt.extend(ids)
        tlens.append(len(ids))
    return (torch.tensor(np.stack(xs)), torch.tensor(tgt, dtype=torch.long), torch.tensor(tlens, dtype=torch.long))


class CRNN(nn.Module):
    def __init__(self, n_classes):
        super().__init__()

        def blk(i, o):
            return nn.Sequential(nn.Conv2d(i, o, 3, 1, 1), nn.BatchNorm2d(o), nn.ReLU(inplace=True))

        self.cnn = nn.Sequential(
            blk(3, 32), nn.MaxPool2d(2, 2),
            blk(32, 64), nn.MaxPool2d(2, 2),
            blk(64, 128), blk(128, 128), nn.MaxPool2d((2, 1), (2, 1)),
            blk(128, 256), blk(256, 256), nn.MaxPool2d((2, 1), (2, 1)),
        )
        self.collapse = nn.Conv2d(256, 256, (3, 1))
        self.rnn = nn.LSTM(256, 128, num_layers=2, bidirectional=True, batch_first=True)
        self.fc = nn.Linear(256, n_classes)

    def forward(self, x):
        f = self.collapse(self.cnn(x)).squeeze(2).permute(0, 2, 1)
        out, _ = self.rnn(f)
        return self.fc(out)


class Export(nn.Module):
    def __init__(self, m):
        super().__init__()
        self.m = m

    def forward(self, x):
        return torch.softmax(self.m(x), dim=2)


def export(model, chars, lang):
    out = BACKEND / "models/ocr" / lang
    out.mkdir(parents=True, exist_ok=True)
    onnx = out / "rec.onnx"
    torch.onnx.export(Export(model), torch.randn(1, 3, H, W), str(onnx), input_names=["x"], output_names=["y"],
                      opset_version=12, dynamo=False, dynamic_axes={"x": {3: "w"}, "y": {1: "t"}})
    (out / "keys.txt").write_text("\n".join(chars) + "\n", encoding="utf-8")
    print("wrote", onnx, "and keys.txt with", len(chars), "characters", flush=True)
    return onnx


def acceptance(onnx, chars, fonts):
    from rapidocr_onnxruntime import RapidOCR
    engine = RapidOCR(params={"Rec.model_path": str(onnx), "Rec.keys_path": str(onnx.parent / "keys.txt")})
    path = sorted(fonts)[0]
    text = "".join(random.choice(sorted(fonts[path])) for _ in range(8))
    img = Image.new("RGB", (640, 120), (255, 255, 255))
    ImageDraw.Draw(img).text((20, 30), text, font=_font(path, 48), fill=(0, 0, 0))
    res, _ = engine(np.array(img))
    got = res[0][1] if res else ""
    print("acceptance expected:", repr(text), "got:", repr(got), flush=True)


def _ckpt_path(args):
    d = pathlib.Path(args.ckpt_dir) if args.ckpt_dir else BACKEND / "models/ocr" / args.lang / "ckpt"
    d.mkdir(parents=True, exist_ok=True)
    return d / "latest.pt"


def _save(path, model, opt, sched, step, chars):
    tmp = path.with_suffix(".tmp")
    torch.save({"model": model.state_dict(), "opt": opt.state_dict(), "sched": sched.state_dict(),
                "step": step, "chars": chars}, tmp)
    os.replace(tmp, path)


def _hf_push(args, local, remote):
    if not args.hf_repo:
        return
    from huggingface_hub import HfApi
    HfApi().upload_file(path_or_fileobj=str(local), path_in_repo=remote,
                        repo_id=args.hf_repo, repo_type="model")


def _hf_pull(args, remote, local):
    import shutil
    from huggingface_hub import hf_hub_download
    got = hf_hub_download(repo_id=args.hf_repo, filename=remote, repo_type="model")
    local.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(got, local)


def train(args):
    chars = language_chars(args.lang)
    if not chars:
        raise SystemExit("No characters for this language.")
    fonts = font_coverage(chars)
    if not fonts:
        raise SystemExit("No installed font covers these characters. Install the Noto fonts first.")
    index = {c: i + 1 for i, c in enumerate(chars)}
    pal = [c["rgb"] for c in rart.reading_subset()]
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    model = CRNN(len(chars) + 1).to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=1e-3)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, args.steps)
    ctc = nn.CTCLoss(blank=0, zero_infinity=True)
    ckpt = _ckpt_path(args)
    if args.hf_repo:
        from huggingface_hub import create_repo
        create_repo(args.hf_repo, repo_type="model", private=True, exist_ok=True)
        if args.resume and not ckpt.is_file():
            try:
                _hf_pull(args, f"ckpt/{args.lang}/latest.pt", ckpt)
                print("pulled checkpoint from", args.hf_repo, flush=True)
            except Exception as e:
                print("no remote checkpoint yet:", str(e)[:120], flush=True)
    start = 1
    if args.resume and ckpt.is_file():
        state = torch.load(ckpt, map_location=dev)
        if state["chars"] != chars:
            raise SystemExit("Checkpoint was made with a different character list. Start a new run.")
        model.load_state_dict(state["model"])
        opt.load_state_dict(state["opt"])
        sched.load_state_dict(state["sched"])
        start = state["step"] + 1
        print(f"resumed from step {state['step']}", flush=True)
    print("device:", dev, "| steps:", args.steps, "| checkpoint:", ckpt, flush=True)
    model.train()
    for step in range(start, args.steps + 1):
        x, tgt, tl = batch(args.batch, fonts, index, pal)
        x, tgt, tl = x.to(dev), tgt.to(dev), tl.to(dev)
        logp = model(x).log_softmax(2).permute(1, 0, 2)
        in_len = torch.full((x.size(0),), logp.size(0), dtype=torch.long, device=dev)
        loss = ctc(logp, tgt, in_len, tl)
        opt.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(model.parameters(), 5.0)
        opt.step()
        sched.step()
        if step % 10 == 0 or step == args.steps:
            print(f"step {step} loss {loss.item():.4f}", flush=True)
        if step % args.ckpt_every == 0 or step == args.steps:
            _save(ckpt, model, opt, sched, step, chars)
            _hf_push(args, ckpt, f"ckpt/{args.lang}/latest.pt")
    onnx = export(model.cpu().eval(), chars, args.lang)
    _hf_push(args, onnx, f"models/{args.lang}/rec.onnx")
    _hf_push(args, onnx.parent / "keys.txt", f"models/{args.lang}/keys.txt")
    acceptance(onnx, chars, fonts)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--lang", required=True)
    ap.add_argument("--steps", type=int, default=550)
    ap.add_argument("--ckpt-every", type=int, default=25)
    ap.add_argument("--ckpt-dir", default=None, help="e.g. a Google Drive folder, so checkpoints survive a session loss")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--hf-repo", default=None, help="Hugging Face model repo, e.g. user/reccord-recogniser")
    ap.add_argument("--batch", type=int, default=2)
    train(ap.parse_args())
