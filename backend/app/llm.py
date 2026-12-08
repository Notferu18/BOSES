"""Tiny client for a local Ollama server (https://ollama.com). Standard library only, nothing leaves the PC."""
import json
import urllib.error
import urllib.request

from . import config


class LLMError(Exception):
    pass


def status():
    """(ready, message). Quick check that Ollama runs and the model is downloaded."""
    if config.LLM_MODE == "off":
        return False, "The local language model is turned off (BOSES_LLM=off)."
    try:
        with urllib.request.urlopen(config.LLM_URL + "/api/tags", timeout=2) as r:
            names = [m.get("name", "") for m in json.load(r).get("models", [])]
    except Exception:
        return False, "Ollama is not running. Install it from ollama.com and start it."
    want = config.LLM_MODEL
    if any(n == want or n == want + ":latest" or n.split(":")[0] == want for n in names):
        return True, "ok"
    return False, f"Model not downloaded. Run:  ollama pull {want}"


def generate(prompt: str, system: str = "", json_mode: bool = True, num_ctx: int = 8192, max_tokens: int = 900) -> str:
    body = {
        "model": config.LLM_MODEL, "prompt": prompt, "system": system, "stream": False, "keep_alive": "3m",
        "options": {"temperature": 0.2, "num_ctx": num_ctx, "num_predict": max_tokens},
    }
    if json_mode:
        body["format"] = "json"
    req = urllib.request.Request(config.LLM_URL + "/api/generate", data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=config.LLM_TIMEOUT) as r:
            return json.load(r).get("response", "")
    except Exception as e:
        raise LLMError(str(e)[:200])
