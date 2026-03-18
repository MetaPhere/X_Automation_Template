"""
llm_providers.py - Multi-provider LLM abstraction for tweet generation.

Supports Anthropic Claude, OpenAI GPT, and Google Gemini.
SDKs are imported lazily so only the active provider's SDK needs to be installed.
"""

import logging
from typing import Optional

logger = logging.getLogger(__name__)


def call_anthropic(
    system_prompt: str,
    user_prompt: str,
    temperature: float,
    max_tokens: int = 1000,
    api_key: str = "",
) -> Optional[str]:
    """Call Anthropic Claude API. Returns raw response text or None."""
    import anthropic

    client = anthropic.Anthropic(api_key=api_key)

    def _rank(model_id: str) -> int:
        mid = model_id.lower()
        if "opus" in mid:
            return 0
        if "sonnet" in mid:
            return 1
        if "haiku" in mid:
            return 2
        return 3

    try:
        available = [m.id for m in client.models.list().data]
        models = sorted(available, key=_rank)[:3]
        logger.info(f"Anthropic models (ranked): {models}")
    except Exception as e:
        logger.warning(f"Could not list Anthropic models: {e}")
        models = [
            "claude-opus-4-5-20251101",
            "claude-sonnet-4-5-20251101",
            "claude-haiku-4-5-20251001",
        ]

    for model_id in models:
        try:
            response = client.messages.create(
                model=model_id,
                max_tokens=max_tokens,
                temperature=temperature,
                system=system_prompt,
                messages=[{"role": "user", "content": user_prompt}],
            )
            return response.content[0].text.strip()
        except Exception as e:
            logger.warning(f"Anthropic model {model_id} failed: {e}")
            if "not_found_error" in str(e).lower():
                continue
    return None


def call_openai(
    system_prompt: str,
    user_prompt: str,
    temperature: float,
    max_tokens: int = 1000,
    api_key: str = "",
) -> Optional[str]:
    """Call OpenAI API. Returns raw response text or None."""
    import openai

    client = openai.OpenAI(api_key=api_key)
    models = ["gpt-4.1", "gpt-4o", "gpt-4-turbo", "gpt-4", "gpt-3.5-turbo"]

    for model_id in models:
        try:
            response = client.chat.completions.create(
                model=model_id,
                max_tokens=max_tokens,
                temperature=temperature,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            logger.warning(f"OpenAI model {model_id} failed: {e}")
            if "model_not_found" in str(e).lower() or "does not exist" in str(e).lower():
                continue
    return None


def call_google(
    system_prompt: str,
    user_prompt: str,
    temperature: float,
    max_tokens: int = 1000,
    api_key: str = "",
) -> Optional[str]:
    """Call Google Gemini API. Returns raw response text or None."""
    import google.generativeai as genai

    genai.configure(api_key=api_key)
    models = ["gemini-2.5-pro", "gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-pro"]

    for model_id in models:
        try:
            model = genai.GenerativeModel(
                model_name=model_id,
                system_instruction=system_prompt,
                generation_config=genai.GenerationConfig(
                    temperature=temperature,
                    max_output_tokens=max_tokens,
                ),
            )
            response = model.generate_content(user_prompt)
            return response.text.strip()
        except Exception as e:
            logger.warning(f"Google model {model_id} failed: {e}")
            if "not found" in str(e).lower() or "not supported" in str(e).lower():
                continue
    return None


PROVIDERS = {
    "anthropic": call_anthropic,
    "openai": call_openai,
    "google": call_google,
}


def call_llm(
    provider: str,
    api_key: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
    max_tokens: int = 1000,
) -> Optional[str]:
    """Unified LLM call. Returns raw text response or None."""
    fn = PROVIDERS.get(provider)
    if fn is None:
        logger.error(f"Unknown LLM provider: '{provider}'. Falling back to anthropic.")
        fn = call_anthropic
    return fn(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=temperature,
        max_tokens=max_tokens,
        api_key=api_key,
    )
