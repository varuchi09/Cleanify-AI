"""
Natural-language explanation layer — synopsis Objective 5:

    "To incorporate a natural-language explanation layer that describes
     detected issues and suggested fixes in plain language for the user."

Methodology §4.3: "an LLM-based module that converts detected issues and
proposed fixes into a plain-language explanation for the reviewer."

Uses the project's single OpenRouter API key (default model
nvidia/nemotron-3-ultra-550b-a55b:free). Every failure path degrades
gracefully to an empty dict — the UI then falls back to the rule-based
description + suggestion already present on each issue.
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List

from app.core.config import settings
from app.models.schemas import DataIssue

MAX_ISSUES_PER_REQUEST = 40      # keep prompts small (free-tier token limits)
# Per-socket timeout for the OpenRouter call. Free-tier models often queue for
# 30-60s before the first token. 90s per attempt keeps the worst case with
# one retry (~98s) inside the Vercel function budget (150s).
REQUEST_TIMEOUT_SECONDS = 90

_SYSTEM_PROMPT = (
    "You are a data-quality tutor helping a non-expert reviewer understand "
    "why each flagged cell in their dataset is a problem and why the "
    "suggested fix is appropriate. Be concrete and plain-language."
)

_USER_PROMPT_TEMPLATE = """\
A dataset named '{filename}' was profiled and these data quality issues were found:

{issue_lines}

Write one short plain-language explanation (max 30 words) per issue that says
WHAT is wrong with the value and WHY the suggested fix helps.
Reply ONLY with a JSON object mapping issue id (as string) to explanation, e.g.
{{"0": "...", "1": "..."}}. No markdown, no commentary."""


def _build_issue_lines(issues: List[DataIssue]) -> str:
    lines = []
    for i, issue in enumerate(issues[:MAX_ISSUES_PER_REQUEST]):
        loc = f"row {issue.row}" if issue.row is not None else "whole column"
        lines.append(
            f'id={i} | type={issue.type.value} | column={issue.column} | {loc} | '
            f'issue: {issue.description} | suggested fix: {issue.suggestion}'
        )
    return "\n".join(lines)


def _extract_json(text: str) -> Dict[str, Any]:
    """Parse the model reply, tolerating code fences and stray prose."""
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.MULTILINE).strip()
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    # Last resort: grab the first {...} block
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if match:
        try:
            parsed = json.loads(match.group(0))
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    return {}


def explain_issues(
    issues: List[DataIssue],
    filename: str = "dataset",
) -> Dict[str, str]:
    """Return {issue_index: plain-language explanation} via OpenRouter.

    Returns {} when no API key is configured or any network/parse error
    occurs — callers treat explanations as optional enrichment.
    """
    if not issues or not settings.OPENROUTER_API_KEY:
        return {}

    payload = {
        "model": settings.OPENROUTER_MODEL,
        "temperature": 0.2,
        # Reasoning models can burn their whole token budget on the internal
        # reasoning trace and return a null `content` — leave headroom.
        "max_tokens": 4000,
        "messages": [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {
                "role": "user",
                "content": _USER_PROMPT_TEMPLATE.format(
                    filename=filename,
                    issue_lines=_build_issue_lines(issues),
                ),
            },
        ],
    }
    request = urllib.request.Request(
        f"{settings.OPENROUTER_BASE_URL}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {settings.OPENROUTER_API_KEY}",
            "HTTP-Referer": "https://aidatacleaningassistant.vercel.app",
            "X-Title": "AI Data Cleaning Assistant",
        },
        method="POST",
    )

    # One retry on transient OpenRouter failures (free tier returns 429/503
    # under load); network timeouts and other errors fail fast.
    body = None
    last_error: Exception | None = None
    for attempt in range(2):
        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
                body = json.loads(response.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as exc:
            last_error = exc
            if exc.code in (429, 500, 502, 503, 504) and attempt == 0:
                print(f"[explanation_layer] HTTP {exc.code}, retrying once")
                time.sleep(3)
                continue
            break
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
            last_error = exc
            break

    if body is None:
        # Log to server stdout (visible in Vercel function logs) — the caller
        # still degrades gracefully to rule-based descriptions.
        print(f"[explanation_layer] LLM call failed: {type(last_error).__name__}: {last_error}")
        return {}

    try:
        content = body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return {}

    # Reasoning models sometimes return null content (or a content-parts
    # array) instead of a plain string.
    if isinstance(content, list):
        content = "".join(
            p.get("text", "") for p in content if isinstance(p, dict)
        )
    if not isinstance(content, str) or not content.strip():
        print("[explanation_layer] empty/null content in LLM response")
        return {}

    raw = _extract_json(content)
    explanations: Dict[str, str] = {}
    for key, value in raw.items():
        if isinstance(value, str) and value.strip():
            # Only keep entries that map to a real issue index
            if str(key).isdigit() and int(key) < len(issues):
                explanations[str(key)] = value.strip()
    return explanations
