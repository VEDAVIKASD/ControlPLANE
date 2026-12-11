"""Stateless text and function calls through the Gemini Developer Interactions API."""

from __future__ import annotations

import json
import os

from detectors.pii.regex_pii import quick_pii_scan
from gateway.providers.base import Provider, ProviderError
from gateway.providers.transport import post_completion

MODEL = "gemini-3.5-flash-lite"
API_ORIGIN = "https://generativelanguage.googleapis.com"
DEFAULT_VERSION = "v1beta"


def invalid_request():
    return ProviderError("Unsupported Gemini request format.", "invalid_provider_request", 400)


def invalid_response():
    return ProviderError(
        "Gemini returned an incomplete or unsupported response.", "provider_response", 502
    )


def text_part(value):
    if not isinstance(value, str):
        raise invalid_request()
    return [{"type": "text", "text": value}]


def history(messages):
    steps = []
    instructions = []
    names = {}
    for msg in messages:
        role = msg["role"]
        content = msg.get("content")
        if role in ("system", "developer"):
            instructions.append(text_part(content)[0]["text"])
        elif role == "user":
            steps.append({"type": "user_input", "content": text_part(content)})
        elif role == "tool":
            call_id = msg["tool_call_id"]
            steps.append(
                {
                    "type": "function_result",
                    "call_id": call_id,
                    "name": names.pop(call_id),
                    "result": text_part(content),
                }
            )
        elif role == "assistant":
            calls = {}
            for call in msg.get("tool_calls", []):
                fn = call["function"]
                call_id = call["id"]
                args = json.loads(fn["arguments"])
                if not isinstance(args, dict) or not isinstance(fn["name"], str):
                    raise invalid_request()
                names[call_id] = fn["name"]
                calls[call_id] = {
                    "type": "function_call",
                    "id": call_id,
                    "name": fn["name"],
                    "arguments": args,
                }
            # References only. Always reconstruct text and calls from the governed message.
            layout = msg.get("gemini_steps")
            if layout is None:
                layout = ([{"type": "model_output"}] if content else []) + [
                    {"type": "function_call", "id": key} for key in calls
                ]
            text_slots = sum(slot.get("type") == "model_output" for slot in layout)
            offset = 0
            for slot in layout:
                kind = slot["type"]
                if kind == "thought":
                    step = {"type": "thought"}
                    if not isinstance(slot.get("signature"), str):
                        raise invalid_request()
                elif kind == "model_output":
                    text_slots -= 1
                    length = slot.get("length", len(content))
                    if type(length) is not int or length < 0:
                        raise invalid_request()
                    end = offset + length if text_slots else len(content)
                    step = {"type": kind, "content": text_part(content[offset:end])}
                    offset = end
                elif kind == "function_call":
                    step = calls.pop(slot["id"], None)
                    if step is None:
                        continue
                else:
                    raise invalid_request()
                if "signature" in slot:
                    if not isinstance(slot["signature"], str):
                        raise invalid_request()
                    step["signature"] = slot["signature"]
                steps.append(step)
            if calls:
                raise invalid_request()
        else:
            raise invalid_request()
    return steps, instructions


class GeminiProvider(Provider):
    provider_name = "google_gemini"
    supports_model_routing = False

    def __init__(self):
        self.fixed_model = os.getenv("GEMINI_MODEL", MODEL)
        version = os.getenv("GEMINI_API_VERSION", DEFAULT_VERSION)
        if self.fixed_model not in {MODEL, "gemini-4-hydrogen"}:
            raise ValueError("Unsupported GEMINI_MODEL")
        if version not in {"v1", "v1beta"}:
            raise ValueError("Unsupported GEMINI_API_VERSION")
        self.endpoint = f"{API_ORIGIN}/{version}/interactions"
        self.key = os.getenv("GEMINI_API_KEY", "").strip()
        self.level = os.getenv("GEMINI_THINKING_LEVEL", "low").lower()
        self.limit = int(os.getenv("GEMINI_MAX_OUTPUT_TOKENS", "256"))
        self.input_limit = int(os.getenv("GEMINI_MAX_REQUEST_BYTES", "32768"))
        self.timeout = float(os.getenv("GEMINI_TIMEOUT_SECONDS", "25"))
        if (
            self.level not in {"low", "medium", "high", "xhigh"}
            or (self.level == "xhigh" and self.fixed_model != "gemini-4-hydrogen")
            or not 1 <= self.limit <= 65536
            or self.input_limit < 1
            or not 0 < self.timeout <= 35
        ):
            raise ValueError("Invalid Gemini thinking level, request limit or timeout")

    def request_body(self, payload):
        steps, instructions = history(payload["messages"])
        limit = payload.get("max_tokens", self.limit)
        if type(limit) is not int or limit < 1:
            raise invalid_request()
        body = {
            "model": self.fixed_model,
            "store": False,
            "input": steps,
            "generation_config": {
                "thinking_level": self.level,
                "max_output_tokens": min(limit, self.limit),
            },
        }
        if instructions:
            body["system_instruction"] = "\n\n".join(instructions)
        for tool in payload.get("tools", []):
            if tool.get("type") != "function":
                raise invalid_request()
            fn = tool["function"]
            if not isinstance(fn["name"], str):
                raise invalid_request()
            declaration = {k: fn[k] for k in ("name", "description", "parameters") if k in fn}
            body.setdefault("tools", []).append({"type": "function", **declaration})
        fmt = payload.get("response_format", {"type": "text"})
        if fmt["type"] in ("json_schema", "json_object"):
            body["response_format"] = {"type": "text", "mime_type": "application/json"}
            if fmt["type"] == "json_schema":
                body["response_format"]["schema"] = fmt["json_schema"]["schema"]
        elif fmt["type"] != "text":
            raise invalid_request()
        # Inspect all outbound user-controlled text, including declarations and schemas.
        # Signatures are opaque protocol data and are never interpreted as content.
        inspected = {
            **body,
            "input": [{k: v for k, v in step.items() if k != "signature"} for step in steps],
        }
        if quick_pii_scan(json.dumps(inspected, ensure_ascii=False)):
            raise ProviderError("Sensitive input withheld from Gemini.", "sensitive_input", 422)
        if len(json.dumps(body, ensure_ascii=False).encode()) > self.input_limit:
            raise ProviderError("Gemini request exceeds configured size.", "request_too_large", 413)
        return body

    async def chat_completion(self, payload):
        if not self.key:
            raise ProviderError("Gemini credential unavailable.", "provider_auth", 503)
        try:
            body = self.request_body(payload)
        except (AttributeError, TypeError, ValueError, KeyError) as exc:
            raise invalid_request() from exc
        try:
            response = await post_completion(
                self.endpoint,
                {"x-goog-api-key": self.key},
                body,
                self.timeout,
            )
        except ProviderError as exc:
            if exc.code == "provider_throttled":
                exc.status = 429
            raise
        try:
            data = response.json()
            return completion(data, {t["name"] for t in body.get("tools", [])}, self.fixed_model)
        except ProviderError as exc:
            exc.usage = token_usage(data)
            raise
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            raise invalid_response() from exc


def token_usage(data):
    raw = data.get("usage")
    if not isinstance(raw, dict):
        return {}
    fields = {
        "prompt_tokens": "total_input_tokens",
        "completion_tokens": "total_output_tokens",
        "thinking_tokens": "total_thought_tokens",
        "total_tokens": "total_tokens",
    }
    return {
        key: raw[field]
        for key, field in fields.items()
        if type(raw.get(field)) is int and raw[field] >= 0
    }


def completion(data, declared, model=MODEL):
    if data.get("model") != model or data.get("status") not in {"completed", "requires_action"}:
        raise invalid_response()
    texts, calls, layout = [], [], []
    for step in data["steps"]:
        kind = step["type"]
        slot = {"type": kind}
        if "signature" in step:
            if not isinstance(step["signature"], str):
                raise invalid_response()
            slot["signature"] = step["signature"]
        if kind == "thought":
            if "signature" not in slot:
                continue
        elif kind == "model_output":
            if any(part["type"] != "text" for part in step["content"]):
                raise invalid_response()
            chunk = "".join(part["text"] for part in step["content"])
            slot["length"] = len(chunk)
            texts.append(chunk)
        elif kind == "function_call":
            args = step["arguments"]
            if (
                step["name"] not in declared
                or not isinstance(args, dict)
                or not isinstance(step["id"], str)
            ):
                raise invalid_response()
            arguments = json.dumps(args, ensure_ascii=False)
            calls.append(
                {
                    "type": "function",
                    "id": step["id"],
                    "function": {"name": step["name"], "arguments": arguments},
                }
            )
            slot["id"] = step["id"]
        else:
            raise invalid_response()
        layout.append(slot)
    if not calls and not any(texts):
        raise invalid_response()
    message = {"role": "assistant", "content": "".join(texts) or None, "gemini_steps": layout}
    if calls:
        message["tool_calls"] = calls
    return {
        "model": model,
        "choices": [
            {"index": 0, "message": message, "finish_reason": "tool_calls" if calls else "stop"}
        ],
        "usage": token_usage(data),
    }
