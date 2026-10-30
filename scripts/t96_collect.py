"""T96 collection: serial calls, append-only raw responses, no database writes."""
import base64
import io
import json
import os
import re
import sys
import time
from pathlib import Path

import httpx
from PIL import Image, ImageOps

from app.services.storage import encode_vlm
from app.services.vision import PROMPT, parse_response, VisionError

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/T96_RAW.jsonl"
SAMPLES = re.findall(r"\| (data/photos/[^|]+\.jpg) \| 入选 \|", (ROOT / "docs/T95_SAMPLES.md").read_text())
assert len(SAMPLES) == 20


def upload(path, group):
    raw = path.read_bytes()
    if group == "C":
        return raw
    size, quality = (2560, 92) if group == "E" else (2048, 85)
    with Image.open(io.BytesIO(raw)) as src:
        image = ImageOps.exif_transpose(src).convert("RGB")
        if max(image.size) < 1024:
            return raw
        image.thumbnail((size, size), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        image.save(buf, "JPEG", quality=quality, subsampling=2)
        return buf.getvalue() if len(buf.getvalue()) < len(raw) else raw


def run(group, sample, run_id):
    path = ROOT / sample
    original = path.with_name(path.stem + "_orig.jpg")
    data = upload(original if original.exists() else path, group)
    size = {"C": 2048, "A": 2048, "B": 1024, "E": 1536}[group]
    import tempfile
    result = {"group": group, "sample": sample, "run": run_id, "upload_bytes": len(data), "source": str(original if original.exists() else path)}
    start = time.monotonic()
    variants = [(size, 92)] + ([(1280, 92), (896, 95)] if group == 'C' and run_id == '3' else [])
    attempts = []
    for side, quality in variants:
        with tempfile.TemporaryDirectory() as tmp:
            vlm = Path(tmp) / 'vlm.jpg'
            encode_vlm(data, vlm, side, quality)
            image = base64.b64encode(vlm.read_bytes()).decode()
        payload = {"model": "qwen3-vl:4b-instruct", "messages": [{"role": "user", "content": [
            {"type": "text", "text": PROMPT}, {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + image}}]}], "temperature": 0, "max_tokens": 800}
        attempt = {'variant': f'{side}q{quality}'}
        attempt_start = time.monotonic()
        try:
            response = httpx.post(os.environ.get("T96_OLLAMA_URL", "http://localhost:11434/v1/chat/completions"), json=payload, timeout=180)
            response.raise_for_status()
            attempt["response"] = response.json()
            content = attempt["response"]["choices"][0]["message"]["content"]
            try:
                attempt["parsed"] = parse_response(content)
            except VisionError as exc:
                attempt["parse_error"] = str(exc)
        except Exception as exc:
            attempt["error"] = repr(exc)
        attempt['seconds'] = time.monotonic() - attempt_start
        attempts.append(attempt)
        if attempt.get('parse_error') != '模型没有识别出食物':
            break
    result.update({k: v for k, v in attempts[-1].items() if k in ('response', 'parsed', 'parse_error', 'error')})
    result['attempts'] = attempts
    if 'parsed' in result:
        result['winning_variant'] = attempts[-1]['variant']
    result["seconds"] = time.monotonic() - start
    with OUT.open("a") as f:
        f.write(json.dumps(result, ensure_ascii=False) + "\n")
    print(group, run_id, path.stem[:8], round(result['seconds'], 2), result.get('error', result.get('parse_error', 'ok')), flush=True)


if __name__ == "__main__":
    group, run_id = sys.argv[1], sys.argv[2]
    existing = set()
    if OUT.exists():
        existing = {(x['group'], x['run'], x['sample']) for x in map(json.loads, OUT.read_text().splitlines())}
    for sample in SAMPLES:
        if (group, run_id, sample) not in existing:
            run(group, sample, run_id)
