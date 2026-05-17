"""
LLM Chat module for asking questions about the parsed PDF report.
Supports multiple providers: Google Gemini (default) and Groq.

Free tier limits (as of 2025):
  - Gemini 1.5 Flash: 15 RPM, 1,500 req/day, 1M context window
  - Groq Llama 3.1 70B: 1M tokens/day, 14,400 TPM, 128k context window

To get API keys:
  - Gemini: https://aistudio.google.com/app/apikey
  - Groq:   https://console.groq.com/keys
"""
import os
from typing import List, Dict, Any, Optional

import streamlit as st

# ---------------------------------------------------------------------------
# Provider configuration
# ---------------------------------------------------------------------------

PROVIDERS = {
    "gemini": {
        "model": "gemini-1.5-flash",
        "api_url": None,
        "key_env": "GOOGLE_API_KEY",
        "secret_path": ["llm", "google_api_key"],
    },
    "groq": {
        "model": "llama-3.1-70b-versatile",
        "api_url": "https://api.groq.com/openai/v1/chat/completions",
        "key_env": "GROQ_API_KEY",
        "secret_path": ["llm", "groq_api_key"],
    },
}

DEFAULT_PROVIDER = "gemini"
QUOTA_EXCEEDED_PREFIX = "[QUOTA_EXCEEDED]"


# ---------------------------------------------------------------------------
# Key management
# ---------------------------------------------------------------------------

def _get_key(provider: str) -> Optional[str]:
    """Fetch API key from Streamlit secrets or environment variable."""
    cfg = PROVIDERS.get(provider)
    if not cfg:
        return None

    # 1. Try Streamlit secrets
    try:
        val = st.secrets
        for key in cfg["secret_path"]:
            val = val.get(key, {})
            if not isinstance(val, dict) and key == cfg["secret_path"][-1]:
                return str(val) if val else None
        if isinstance(val, str) and val:
            return val
    except (FileNotFoundError, AttributeError):
        pass

    # 2. Fallback to environment variable
    return os.environ.get(cfg["key_env"])


def is_configured(provider: Optional[str] = None) -> bool:
    """Return True if at least one provider has a valid API key."""
    provider = provider or DEFAULT_PROVIDER
    return _get_key(provider) is not None


def _detect_provider() -> str:
    """Auto-detect which provider to use based on available keys."""
    for name in (DEFAULT_PROVIDER, *PROVIDERS.keys()):
        if _get_key(name):
            return name
    return DEFAULT_PROVIDER


# ---------------------------------------------------------------------------
# Prompt building
# ---------------------------------------------------------------------------

def _build_system_prompt(pdf_text: str) -> str:
    return (
        "You are a helpful project management assistant. You have the full text of a "
        "monthly construction progress report below. Answer the user's question using "
        "ONLY the information contained in the report. If the answer is not in the "
        "report, clearly say so. Keep your answer concise and factual.\n\n"
        f"--- REPORT TEXT ---\n{pdf_text}\n--- END REPORT ---"
    )


# ---------------------------------------------------------------------------
# Error handling helpers
# ---------------------------------------------------------------------------

def _is_quota_error(error_text: str, status_code: Optional[int] = None) -> bool:
    """Detect if an error message indicates quota / rate-limit / billing exhaustion."""
    text = error_text.lower()
    indicators = [
        "quota", "rate limit", "too many requests", "limit exceeded",
        "insufficient quota", "billing", "account balance", "out of funds",
        "token limit", "exceeded your current quota", "capacity",
        "resource exhausted", "limit",
    ]
    has_indicator = any(ind in text for ind in indicators)
    is_429 = status_code == 429
    is_403 = status_code == 403 and ("quota" in text or "billing" in text or "limit" in text)
    return has_indicator or is_429 or is_403


def _quota_error(message: str) -> str:
    """Return a standardized quota-exceeded response string."""
    return f"{QUOTA_EXCEEDED_PREFIX} {message}"


# ---------------------------------------------------------------------------
# Provider implementations
# ---------------------------------------------------------------------------

def _ask_gemini(
    pdf_text: str,
    user_question: str,
    chat_history: Optional[List[Dict[str, str]]] = None,
) -> str:
    try:
        from google import genai
        from google.genai import types
    except ImportError:
        return "⚠️ `google-genai` is not installed. Run: uv add google-genai"

    api_key = _get_key("gemini")
    if not api_key:
        return "⚠️ Google API key not found."

    client = genai.Client(api_key=api_key)
    model = PROVIDERS["gemini"]["model"]
    system_prompt = _build_system_prompt(pdf_text)

    contents: List[types.Content] = [
        types.Content(role="user", parts=[types.Part(text=system_prompt)])
    ]

    if chat_history:
        for turn in chat_history:
            contents.append(
                types.Content(role="user", parts=[types.Part(text=turn["question"])])
            )
            contents.append(
                types.Content(role="model", parts=[types.Part(text=turn["answer"])])
            )
    contents.append(
        types.Content(role="user", parts=[types.Part(text=user_question)])
    )

    try:
        response = client.models.generate_content(model=model, contents=contents)
        if not response.text:
            return "⚠️ The model could not generate a response (possibly blocked by safety settings)."
        return response.text
    except Exception as e:
        error_str = str(e)
        if _is_quota_error(error_str):
            return _quota_error(
                "Your Google Gemini free quota has been exhausted. "
                "Please wait a moment and try again, or switch to Groq."
            )
        return f"⚠️ Gemini error: {e}"


def _ask_groq(
    pdf_text: str,
    user_question: str,
    chat_history: Optional[List[Dict[str, str]]] = None,
) -> str:
    import requests

    api_key = _get_key("groq")
    if not api_key:
        return "⚠️ Groq API key not found."

    system_prompt = _build_system_prompt(pdf_text)
    messages = [{"role": "system", "content": system_prompt}]

    if chat_history:
        for turn in chat_history:
            messages.append({"role": "user", "content": turn["question"]})
            messages.append({"role": "assistant", "content": turn["answer"]})
    messages.append({"role": "user", "content": user_question})

    payload = {
        "model": PROVIDERS["groq"]["model"],
        "messages": messages,
        "temperature": 0.3,
        "max_tokens": 2048,
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    try:
        resp = requests.post(
            PROVIDERS["groq"]["api_url"],
            headers=headers,
            json=payload,
            timeout=60,
        )
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"]
    except requests.HTTPError as e:
        status = e.response.status_code if e.response else None
        body = {}
        try:
            body = e.response.json()
        except Exception:
            pass
        err_msg = str(body.get("error", {}).get("message", str(e)))
        if _is_quota_error(err_msg, status):
            return _quota_error(
                "Your Groq free quota has been exhausted. "
                "Please try again later or switch to Gemini."
            )
        return f"⚠️ Groq error: {err_msg}"
    except Exception as e:
        return f"⚠️ Groq error: {e}"


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def ask_llm(
    pdf_text: str,
    user_question: str,
    chat_history: Optional[List[Dict[str, str]]] = None,
    provider: Optional[str] = None,
) -> str:
    """
    Ask a question about the PDF.

    Args:
        pdf_text: Full raw text extracted from the PDF.
        user_question: User's question.
        chat_history: Prior conversation turns [{"question": ..., "answer": ...}].
        provider: Explicit provider name ("gemini" or "groq").
                  Auto-detected if None.

    Returns:
        The LLM's answer as a string.
        If the provider quota is exceeded, the string starts with
        "[QUOTA_EXCEEDED]" so the UI can disable the chat gracefully.
    """
    chosen = provider or _detect_provider()

    if chosen == "gemini":
        return _ask_gemini(pdf_text, user_question, chat_history)
    elif chosen == "groq":
        return _ask_groq(pdf_text, user_question, chat_history)
    else:
        return f"⚠️ Unknown provider: {chosen}"
