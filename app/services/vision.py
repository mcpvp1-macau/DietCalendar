"""食物视觉识别及模型输出解析。"""

import ast
import base64
import json
import math
import re
from pathlib import Path

VLM_JSON_EXAMPLE = '{"items":[{"name":"米饭","grams":180,"method":"蒸","confidence":0.8}],"reference":"无","notes":""}'
PROMPT = """你是食物分量估计器。看这张照片，逐项列出你看到的食物和饮品。
只输出 JSON，不要解释，不要给热量数字。
每项字段：name（中文常用名）、grams（可食部熟重，整数）、method（蒸/煮/炒/煎/炸/烤/生/其他）、confidence（0 到 1）。
有餐具、手掌、刻度时用它校准体积；汤类只算固体部分。
格式：""" + VLM_JSON_EXAMPLE
METHODS = {"蒸", "煮", "炒", "煎", "炸", "烤", "生", "其他"}


class VisionError(RuntimeError):
    """识别或解析失败。"""


def build_messages(image_bytes: bytes) -> list[dict]:
    encoded = base64.b64encode(image_bytes).decode("ascii")
    return [{"role": "user", "content": [
        {"type": "text", "text": PROMPT},
        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + encoded}},
    ]}]


def parse_response(text: str) -> dict:
    """提取并校验模型返回的对象。"""
    cleaned = re.sub(r"```(?:json)?\s*|```", "", text, flags=re.IGNORECASE).strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start < 0 or end < start:
        raise VisionError("模型返回的 JSON 无效")
    candidate = cleaned[start:end + 1]
    try:
        try:
            data = json.loads(candidate)
        except json.JSONDecodeError:
            try:
                data = json.loads(re.sub(r",\s*([}\]])", r"\1", candidate))
            except json.JSONDecodeError:
                data = ast.literal_eval(candidate)
    except (ValueError, SyntaxError, TypeError, RecursionError) as exc:
        raise VisionError("模型返回的 JSON 无效") from exc
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise VisionError("模型返回的食物列表无效")
    if not data["items"]:
        raise VisionError("模型没有识别出食物")
    items = []
    for item in data["items"]:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not item["name"].strip():
            raise VisionError("模型返回的食物名称无效")
        try:
            grams = item.get("grams")
            if isinstance(grams, str):
                grams = re.sub(r"\s*[gG克]\s*$", "", grams.strip())
            grams = float(grams)
            confidence = float(item.get("confidence"))
            if not math.isfinite(grams) or not 1 <= grams <= 2000 or not math.isfinite(confidence):
                raise ValueError("数值超出范围")
        except (TypeError, ValueError, OverflowError) as exc:
            raise VisionError("模型返回的食物数值无效") from exc
        method = item.get("method")
        items.append({**item, "name": item["name"].strip(), "grams": grams,
                      "method": method if isinstance(method, str) and method in METHODS else "其他",
                      "confidence": min(1.0, max(0.0, confidence))})
    return {**data, "items": items}


def estimate(image_path: Path) -> dict:
    """同步调用本机 Ollama。"""
    import httpx
    from app.config import Settings

    try:
        image = image_path.read_bytes()
        settings = Settings()
        response = httpx.post(settings.ollama_url.rstrip("/") + "/chat/completions",
                              headers={"Authorization": "Bearer ollama"},
                              json={"model": settings.vision_model, "messages": build_messages(image),
                                    "temperature": 0, "max_tokens": 800}, timeout=180)
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
    except httpx.TimeoutException as exc:
        raise VisionError("识别请求超时") from exc
    except httpx.HTTPStatusError as exc:
        raise VisionError("识别请求失败，状态码 {}".format(exc.response.status_code)) from exc
    except httpx.HTTPError as exc:
        raise VisionError("识别请求失败：{}".format(exc)) from exc
    except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
        raise VisionError("读取图片或模型响应失败：{}".format(exc)) from exc
    if not isinstance(content, str):
        raise VisionError("模型返回的内容无效")
    return parse_response(content)
