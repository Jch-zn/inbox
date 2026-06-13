"""LLM client for M4. Wraps MiniMax-M3 chat completions (OpenAI compatible).

Two public methods:
    classify_text(text) -> {category, tags, confidence, summary}
    describe_image(path, hint) -> {category, tags, summary, contains_secrets}

API key is read only from settings.minimax_api_key; never hardcoded.
Prompts are kept ASCII-only to dodge Windows source-file encoding traps;
Chinese category names appear only inside the ZH_TO_CAT map for fallback.
"""
from __future__ import annotations

import base64
import json
import logging
import re
from pathlib import Path

import httpx

from .config import settings

logger = logging.getLogger("inbox.llm")

MINIMAX_TIMEOUT = 30.0

VALID_CATEGORIES = ("vault", "idea", "quote", "guide", "link", "code", "misc")

# Chinese category synonyms the LLM might return; kept as \u escapes to stay ASCII-safe.
ZH_TO_CAT = {
    "\u51ed\u636e": "vault", "\u5bc6\u94a5": "vault", "\u5bc6\u7801": "vault", "\u51ed\u8bc1": "vault",
    "\u60f3\u6cd5": "idea", "\u7075\u611f": "idea", "\u95ee\u9898": "idea",
    "\u4f73\u53e5": "quote", "\u5f15\u7528": "quote", "\u540d\u8a00": "quote",
    "\u653b\u7565": "guide", "\u6559\u7a0b": "guide", "\u8d44\u6e90": "guide",
    "\u94fe\u63a5": "link", "\u7f51\u5740": "link", "\u7f51\u9875": "link",
    "\u4ee3\u7801": "code", "\u4ee3\u7801\u7247": "code",
    "\u5176\u4ed6": "misc", "\u6742\u9879": "misc",
}


class MinimaxError(Exception):
    pass


class MinimaxClient:
    def __init__(self, base_url: str, api_key: str, model: str):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model

    @classmethod
    def from_settings(cls):
        return cls(
            base_url=settings.minimax_base_url,
            api_key=settings.minimax_api_key,
            model=settings.minimax_model,
        )

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def classify_text(self, text: str) -> dict:
        if not self.is_configured():
            raise MinimaxError("MINIMAX_API_KEY not set")
        if not text or not text.strip():
            raise MinimaxError("text is empty")
        prompt = self._text_prompt(text)
        content = self._chat(prompt, json_mode=True)
        return self._parse(content, expect_secrets=False)

    def describe_image(self, image_path: str, hint: str = "") -> dict:
        if not self.is_configured():
            raise MinimaxError("MINIMAX_API_KEY not set")
        p = Path(image_path)
        if not p.is_file():
            raise MinimaxError("image not found: " + str(image_path))
        b64 = base64.b64encode(p.read_bytes()).decode("ascii")
        suf = p.suffix.lstrip(".").lower()
        mime = {
            "jpg": "image/jpeg", "jpeg": "image/jpeg",
            "png": "image/png", "webp": "image/webp",
            "gif": "image/gif",
        }.get(suf, "image/jpeg")
        data_url = "data:" + mime + ";base64," + b64
        content = self._chat_multimodal(self._image_prompt(hint), data_url, json_mode=True)
        return self._parse(content, expect_secrets=True)

    @staticmethod
    def _text_prompt(text: str) -> str:
        # Keep prompts ASCII-only to dodge Windows source-file encoding issues.
        return (
            "You classify items for a personal inbox.\n"
            "Allowed categories (must be exactly one of these English words):\n"
            "vault(credential/key) / idea(thought/inspiration) / quote(good-sentence/quote) / "
            "guide(guide/tutorial) / link(URL) / code(code-snippet) / misc(other)\n\n"
            "Analyze the content below and return strict JSON only, no other text or markdown:\n"
            "{\"category\": \"<one of the above>\", \"tags\": [\"tag1\", \"tag2\"], "
            "\"confidence\": 0.0-1.0, \"summary\": \"one-line summary, <= 30 chars\"}\n\n"
            "Content to classify:\n" + text[:4000]
        )

    @staticmethod
    def _image_prompt(hint: str) -> str:
        return (
            "Analyze this image.\n"
            "Allowed categories (must be exactly one of these English words):\n"
            "vault(credential/key) / idea(thought/inspiration) / quote(good-sentence/quote) / "
            "guide(guide/tutorial) / link(URL) / code(code-snippet) / misc(other)\n\n"
            "Special notes:\n"
            "- If the image contains API keys, passwords, tokens, or private keys, contains_secrets MUST be true\n"
            "- summary should be concise (<= 30 chars)\n"
            "Return strict JSON:\n"
            "{\"category\": \"<one of the above>\", \"tags\": [\"tag1\"], "
            "\"summary\": \"...\", \"contains_secrets\": false}\n\n"
            + ("Attached text:\n" + hint[:500] if hint else "")
        )

    def _chat(self, prompt: str, json_mode: bool = True) -> str:
        return self._post({
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.2,
            **({"response_format": {"type": "json_object"}} if json_mode else {}),
        })

    def _chat_multimodal(self, prompt_text: str, image_data_url: str, json_mode: bool = True) -> str:
        return self._post({
            "model": self.model,
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt_text},
                    {"type": "image_url", "image_url": {"url": image_data_url}},
                ],
            }],
            "temperature": 0.2,
            **({"response_format": {"type": "json_object"}} if json_mode else {}),
        })

    def _post(self, payload: dict) -> str:
        url = self.base_url + "/chat/completions"
        headers = {
            "Authorization": "Bearer " + self.api_key,
            "Content-Type": "application/json",
        }
        try:
            r = httpx.post(url, headers=headers, json=payload, timeout=MINIMAX_TIMEOUT)
        except httpx.HTTPError as e:
            raise MinimaxError("network error: " + str(e)) from e
        if r.status_code >= 400:
            raise MinimaxError("HTTP " + str(r.status_code) + ": " + r.text[:500])
        data = r.json()
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as e:
            raise MinimaxError("malformed response") from e
        if not isinstance(content, str):
            raise MinimaxError("content is not a string")
        return content

    @staticmethod
    def _parse(content: str, expect_secrets: bool) -> dict:
        try:
            obj = json.loads(content)
        except json.JSONDecodeError:
            m = re.search(r"\{.*\}", content, re.DOTALL)
            if not m:
                raise MinimaxError("LLM did not return JSON: " + content[:200])
            try:
                obj = json.loads(m.group(0))
            except json.JSONDecodeError as e:
                raise MinimaxError("invalid JSON from LLM") from e
        if not isinstance(obj, dict):
            raise MinimaxError("LLM returned non-object JSON")

        out = {
            "category": str(obj.get("category", "misc")),
            "tags": obj.get("tags", []) or [],
            "summary": str(obj.get("summary", "") or ""),
        }
        conf = obj.get("confidence")
        if isinstance(conf, (int, float)):
            out["confidence"] = max(0.0, min(1.0, float(conf)))
        else:
            out["confidence"] = 0.5
        if expect_secrets:
            out["contains_secrets"] = bool(obj.get("contains_secrets", False))

        if out["category"] not in VALID_CATEGORIES:
            matched = False
            for zh, en in ZH_TO_CAT.items():
                if zh in out["category"]:
                    out["category"] = en
                    matched = True
                    break
            if not matched:
                out["category"] = "misc"

        if not isinstance(out["tags"], list):
            out["tags"] = []
        out["tags"] = [str(t)[:32] for t in out["tags"][:10]]
        return out
