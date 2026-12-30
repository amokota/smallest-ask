"""One call to a language model that answers in a fixed JSON shape.

Local by default (Ollama). Set SMALLEST_ASK_MODEL to a claude-... name, or to NAME@https://host/v1 for an OpenAI-style API.
"""
import json
import os
import urllib.request

OLLAMA = os.environ.get("OLLAMA_URL", "http://localhost:11434")
MODEL = os.environ.get("SMALLEST_ASK_MODEL", "qwen3.5:9b")


def post(url, body, key=None):
    head = {"Content-Type": "application/json", **({"Authorization": f"Bearer {key}"} if key else {})}
    with urllib.request.urlopen(urllib.request.Request(url, json.dumps(body).encode(), head), timeout=180) as r:
        return json.load(r)


def ask(system, user, schema, model=None, limit=500):
    model = model or MODEL
    if model.startswith("claude-"):
        import anthropic
        r = anthropic.Anthropic().beta.messages.create(
            model=model, max_tokens=limit + 4000, system=system, messages=[dict(role="user", content=user)],
            output_config=dict(effort="low", format=dict(type="json_schema", schema=schema)),
            betas=["server-side-fallback-2026-07-01"], fallbacks="default")
        if r.stop_reason != "end_turn":
            raise RuntimeError(f"no usable answer ({r.stop_reason})")
        return json.loads("".join(b.text for b in r.content if b.type == "text"))
    messages = [dict(role="system", content=system), dict(role="user", content=user)]
    if "@" in model:
        name, base = model.split("@", 1)
        r = post(base.rstrip("/") + "/chat/completions", dict(model=name, messages=messages, max_tokens=limit, response_format=dict(
            type="json_schema", json_schema=dict(name="answer", schema=schema, strict=True))), os.environ.get("MODEL_API_KEY"))
        return json.loads(r["choices"][0]["message"]["content"])
    r = post(OLLAMA + "/api/chat", dict(model=model, messages=messages, stream=False, think=False, format=schema, keep_alive="15m",
                                        options=dict(temperature=0, seed=1, num_ctx=4096, num_predict=limit)))
    return json.loads(r["message"]["content"])
