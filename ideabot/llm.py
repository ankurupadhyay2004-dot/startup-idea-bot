"""Talks to a local open-source model through Ollama. Also has a fake model for testing."""

import json
import re

import requests


class LLMError(Exception):
    pass


def parse_json(text):
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            pass
    raise LLMError("Model did not return valid JSON")


class OllamaLLM:
    def __init__(self, cfg):
        c = cfg["llm"]
        self.url = c["url"]
        self.model = c["model"]
        self.num_ctx = int(c["num_ctx"])
        self.timeout = int(c["timeout_seconds"])

    def check(self):
        try:
            tags = requests.get(f"{self.url}/api/tags", timeout=15).json()
        except Exception as exc:
            raise LLMError(
                f"Cannot reach Ollama at {self.url}. Is it running? (start it with: ollama serve)"
            ) from exc
        names = {m.get("name", "") for m in tags.get("models", [])}
        wanted = self.model if ":" in self.model else self.model + ":latest"
        if wanted not in names and self.model not in names:
            raise LLMError(f"Model '{self.model}' is not downloaded. Run: ollama pull {self.model}")

    def chat(self, system, user, *, kind, as_json=True, temperature=0.3):
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        for attempt in range(3):
            payload = {
                "model": self.model,
                "messages": messages,
                "stream": False,
                "options": {"temperature": temperature, "num_ctx": self.num_ctx},
            }
            if as_json:
                payload["format"] = "json"
            resp = requests.post(f"{self.url}/api/chat", json=payload, timeout=self.timeout)
            resp.raise_for_status()
            content = resp.json().get("message", {}).get("content", "")
            if not as_json:
                return content
            try:
                return parse_json(content)
            except LLMError:
                messages = messages + [
                    {"role": "assistant", "content": content},
                    {"role": "user", "content": "That was not valid JSON. Reply again with ONLY the JSON object."},
                ]
        raise LLMError(f"Step '{kind}': model kept returning invalid JSON")


class MockLLM:
    """Deterministic fake model so the pipeline can be tested without Ollama."""

    model = "mock"

    def check(self):
        return True

    def chat(self, system, user, *, kind, as_json=True, temperature=0.3):
        if kind == "trends":
            ids = re.findall(r"\[(S\d+)\]", user)
            return {
                "trends": [
                    {"trend": "First-time internet users want help in Hindi", "why": "Many posts about Hindi-first apps", "evidence": ids[:3]},
                    {"trend": "Small sellers moving to UPI and WhatsApp", "why": "News about small-town digital payments", "evidence": ids[3:5]},
                ]
            }
        if kind == "merge":
            rids = re.findall(r"(R\d+):", user)
            return {
                "themes": [
                    {"theme": "Hindi-first help for new smartphone users", "why": "Strong demand signal", "from": rids[::2] or rids},
                    {"theme": "Small-town sellers going digital", "why": "Payments and WhatsApp commerce rising", "from": rids[1::2] or rids},
                ]
            }
        if kind == "ideas":
            return {
                "ideas": [
                    {
                        "name": f"Test Idea {n}",
                        "one_liner": f"Sample idea number {n} for testing the pipeline",
                        "target_user": "Small-town shop owners",
                        "problem": "Sample problem",
                        "solution": "Sample offline Hindi app",
                        "why_now": "Sample reason",
                        "monetization": "Ads, optional ₹49 plan",
                        "running_cost": "Near ₹0 (offline)",
                        "themes": ["T1"] if n % 2 else ["T2"],
                    }
                    for n in range(1, 7)
                ]
            }
        if kind == "scores":
            ids = re.findall(r"(I\d+):", user)
            crit = re.findall(r"^- (\w+):", user, flags=re.M)
            return {
                "scores": [
                    {"idea": i, **{c: (3 + (k + j) % 3) for j, c in enumerate(crit)}, "reason": "Sample reason"}
                    for k, i in enumerate(ids)
                ]
            }
        if kind == "sparks":
            return {"sparks": [{"spark": f"Sample spark {n}", "theme": "T1"} for n in range(1, 4)]}
        if kind == "deep_dive":
            return {
                "problem": "Sample problem in detail.",
                "target_users": "Sample users.",
                "solution": "Sample solution.",
                "key_features": ["Feature A", "Feature B", "Feature C"],
                "why_now": "Sample why-now, backed by T1.",
                "monetization": "Banner + rewarded ads; later ₹49/month ad-free.",
                "running_cost": "About ₹0 with offline data and Firebase free tier (Assumption).",
                "competition": "Assumption: a few generic apps exist; none Hindi-first.",
                "mvp_plan": ["Week 1: core screen", "Week 2: Hindi content", "Week 3: ads + Play Store"],
                "risks": ["Low ad rates in India", "Hard to get first users"],
                "assumptions": ["Users will open it daily", "Competitors are weak in Hindi"],
                "validation_steps": ["Talk to 10 shop owners", "Post a demo in 3 WhatsApp groups"],
                "search_keywords": ["hindi app small shop", "kirana app India"],
            }
        return {}
