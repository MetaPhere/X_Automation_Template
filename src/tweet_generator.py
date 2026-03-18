"""
tweet_generator.py - Generate viral, persona-driven tweets via AI.

Reads system prompt and handle from config.json instead of hardcoding.
"""

import json
import logging
import random
import re
from datetime import datetime, timezone
from typing import Optional

from llm_providers import call_llm

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Tweet prompt — expanded hook-style guide with viral examples
# ---------------------------------------------------------------------------
TWEET_PROMPT = """\
PERSONA: {persona}

TOPIC: {topic}
KEY INSIGHT: {seed_fact}
DATA POINT: {seed_data}

TWEET STYLE: {hook_style}

STYLE GUIDE:
- shocking_stat: Lead with a jaw-dropping number.
- counterintuitive: Say something that sounds wrong but is true.
- listicle: "3 things people waste money on:" — then list with line breaks.
- mistake_call_out: "The #1 mistake:" — name it, explain the cost.
- hot_take: Take a strong, polarizing stance. Be opinionated. Invite debate.
- story_hook: "I met a guy who..." — short anecdote with a lesson.
- myth_buster: "Everyone says X. They're wrong. Here's why:"
- secret_reveal: "Nobody talks about this, but..." or "What they won't tell you:"
- comparison: "X vs Y — and it's not even close." Side-by-side with clear winner.
- one_liner: A single devastating sentence. Under 100 chars. Maximum punch.

{cta_instruction}

FORMAT RULES:
1. Tweet MUST be {max_chars} characters or fewer{cta_char_note}.
2. Use line breaks between ideas. Don't write a paragraph.
3. No hashtags. No markdown. No quotes around the tweet.
4. Be specific. Use real numbers, not vague claims.
5. Write the tweet people will screenshot and send to their friends.

Respond with ONLY valid JSON:
{{"tweet": "your tweet here", "infographic": {{"type": "stat_callout", "color_scheme": "gold_dark", "title": "Title", "subtitle": "Subtitle", "data": {{"stat": "Value", "context": "Context"}}}} }}"""


def select_cta(config: dict) -> tuple[Optional[str], str]:
    """Pick a CTA based on weighted strategy from config.

    Returns:
        (cta_text or None, cta_type)  where cta_type is 'none' | 'soft' | 'engagement'
    """
    handle = config.get("account_handle", "@Bot")

    # Default CTAs using handle from config
    default_soft = [
        f"Follow {handle} for more.",
        "Repost this if someone you know needs to hear it.",
        "Save this before you forget.",
    ]
    default_engagement = [
        "Agree or disagree?",
        "What would you add to this list?",
        "Most people won't do this. Will you?",
        "Drop a comment if this hit home.",
        "Reply with your experience.",
    ]

    strategy = config.get("cta_strategy", {})
    weights = [
        strategy.get("no_cta_weight", 40),
        strategy.get("soft_cta_weight", 30),
        strategy.get("engagement_cta_weight", 30),
    ]
    choice = random.choices(["none", "soft", "engagement"], weights=weights, k=1)[0]

    if choice == "soft":
        pool = config.get("soft_ctas", default_soft)
        return random.choice(pool), "soft"
    elif choice == "engagement":
        pool = config.get("engagement_ctas", default_engagement)
        return random.choice(pool), "engagement"
    else:
        return None, "none"


def _build_cta_instruction(cta_text: Optional[str], max_tweet_length: int) -> tuple[str, int, str]:
    """Build the CTA instruction block, effective max chars, and char note for the prompt."""
    if cta_text:
        max_chars = max_tweet_length - len(cta_text) - 2  # 2 for "\n" separator
        instruction = (
            f'END the tweet with this CTA as the final line:\n"{cta_text}"\n'
            f"The CTA counts toward the character limit."
        )
        char_note = " (including the CTA)"
    else:
        max_chars = max_tweet_length
        instruction = "Do NOT include any call-to-action or 'follow me' line. Let the content speak for itself."
        char_note = ""
    return instruction, max_chars, char_note


def _select_hook_style(style_rotation: list) -> str:
    day_index = datetime.now(timezone.utc).weekday()
    return style_rotation[day_index % len(style_rotation)]


def _lenient_json_parse(raw: str) -> Optional[dict]:
    """Extremely robust JSON extraction and parsing."""
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass

    match = re.search(r"(\{.*\})", raw, re.DOTALL)
    if not match:
        return None

    json_str = match.group(1)

    try:
        return json.loads(json_str)
    except json.JSONDecodeError:
        cleaned = re.sub(r'(?<=[:",])\s*\n\s*(?=[^",]*")', r' ', json_str)
        try:
            return json.loads(cleaned)
        except Exception:
            return None


def _validate_and_trim_tweet(tweet: str, max_length: int, cta: Optional[str]) -> Optional[str]:
    """Ensure tweet is within character limit. If over, attempt to trim body while preserving CTA."""
    if not tweet:
        return None

    tweet = tweet.strip().strip('"').strip("'")
    if len(tweet) <= max_length:
        return tweet

    logger.warning(f"Tweet is {len(tweet)} chars (limit: {max_length}). Trimming...")

    if cta:
        cta_stripped = cta.strip()
        max_body = max_length - len(cta_stripped) - 5

        if cta_stripped.lower() in tweet.lower():
            body_part = tweet.lower().split(cta_stripped.lower())[0].strip()
            trimmed_body = body_part[:max_body]
        else:
            trimmed_body = tweet[:max_body]

        for boundary in (". ", "! ", "? ", "\n"):
            idx = trimmed_body.rfind(boundary)
            if idx > max_body // 2:
                trimmed_body = trimmed_body[:idx + 1]
                break

        return f"{trimmed_body.rstrip()}... {cta_stripped}"
    else:
        trimmed = tweet[:max_length]
        for boundary in (". ", "! ", "? ", "\n"):
            idx = trimmed.rfind(boundary)
            if idx > max_length // 2:
                trimmed = trimmed[:idx + 1]
                break
        return trimmed.rstrip()


def generate_tweet(
    topic: str,
    seed_fact: str,
    seed_data: str,
    persona: str,
    config: dict,
    provider: str = "anthropic",
    api_key: str = "",
    recent_history: list[str] = None,
    cta_text: Optional[str] = None,
    cta_type: str = "none",
    system_prompt: str = "",
) -> tuple[Optional[str], Optional[dict]]:
    hook_style = _select_hook_style(config["tweet_style_rotation"])
    max_tweet_length = config["max_tweet_length"]

    # Use system prompt from config if not passed explicitly
    if not system_prompt:
        handle = config.get("account_handle", "@Bot")
        system_prompt = config.get(
            "system_prompt",
            f"You are {handle}. Write viral tweets."
        )

    cta_instruction, max_chars, cta_char_note = _build_cta_instruction(cta_text, max_tweet_length)

    prompt = TWEET_PROMPT.format(
        persona=persona,
        topic=topic,
        seed_fact=seed_fact,
        seed_data=seed_data,
        hook_style=hook_style,
        cta_instruction=cta_instruction,
        max_chars=max_chars,
        cta_char_note=cta_char_note,
    )

    for attempt in range(2):
        temp = 0.85 if attempt == 0 else 0.6
        logger.info(f"LLM Call: provider={provider} (Attempt {attempt+1}, temp={temp})")

        raw = call_llm(
            provider=provider,
            api_key=api_key,
            system_prompt=system_prompt,
            user_prompt=prompt,
            temperature=temp,
        )
        if not raw:
            continue

        parsed = _lenient_json_parse(raw)
        if parsed and parsed.get("tweet"):
            tweet_text = parsed["tweet"]
            valid_tweet = _validate_and_trim_tweet(tweet_text, max_tweet_length, cta_text)
            return valid_tweet, parsed.get("infographic")

        # EMERGENCY FALLBACK: Regex extraction
        text_match = re.search(r'"tweet"\s*:\s*"(.*?)"(?=\s*[,}])', raw, re.DOTALL)
        if text_match:
            tweet_val = text_match.group(1).replace('\\n', '\n').replace('\\"', '"')
            valid_tweet = _validate_and_trim_tweet(tweet_val, max_tweet_length, cta_text)
            if valid_tweet:
                logger.info("Recovered tweet text via Emergency Regex.")
                return valid_tweet, None

    return None, None
