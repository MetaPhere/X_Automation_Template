"""
main.py - Twitter Bot Entrypoint (Template)

Flow:
  1. Load config.json
  2. Load credentials from environment variables (GitHub Secrets / .env)
  3. Fetch trending topic (regional → global → evergreen fallback)
  4. Generate tweet text + infographic spec via AI
  5. Render infographic PNG
  6. Post tweet + image to Twitter/X
  7. Send confirmation email with infographic embedded
  8. Write GitHub Actions job summary

Exit codes:
  0 = success (tweet posted, or dry run completed)
  1 = partial success (tweet posted but email failed — non-fatal)
  2 = fatal failure (tweet not posted)
"""

import json
import logging
import os
import random
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%SZ",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("tweet_bot")


# ---------------------------------------------------------------------------
# GitHub Actions job summary helper
# ---------------------------------------------------------------------------
def write_summary(content: str) -> None:
    """Write Markdown to GitHub Actions job summary tab."""
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        try:
            with open(summary_path, "a", encoding="utf-8") as f:
                f.write(content + "\n")
        except OSError as e:
            logger.warning(f"Could not write to GITHUB_STEP_SUMMARY: {e}")
    else:
        # Local run — just print
        print("\n" + "=" * 60)
        print("JOB SUMMARY (local run)")
        print("=" * 60)
        print(content)
        print("=" * 60 + "\n")


# ---------------------------------------------------------------------------
# Config loading
# ---------------------------------------------------------------------------
def load_config() -> dict:
    """Load config.json — searches multiple candidate paths."""
    candidates = [
        Path(__file__).parent.parent / "config.json",  # Repo root (normal)
        Path("config.json"),                            # If run from repo root
        Path(__file__).parent / "config.json",          # If run from src/
    ]
    for path in candidates:
        if path.exists():
            with open(path, encoding="utf-8") as f:
                config = json.load(f)
            logger.info(f"Config loaded from: {path.resolve()}")
            return config

    logger.error("config.json not found. Checked: " + ", ".join(str(p) for p in candidates))
    sys.exit(2)


# ---------------------------------------------------------------------------
# Credentials loading
# ---------------------------------------------------------------------------
def load_credentials(require_email: bool = True) -> dict:
    """
    Load API credentials from environment (GitHub Secrets in Actions, .env locally).
    Exits with code 2 if any required credential is missing.
    """
    load_dotenv()  # No-op in GitHub Actions (env vars already set)

    required = [
        "TWITTER_API_KEY",
        "TWITTER_API_SECRET",
        "TWITTER_ACCESS_TOKEN",
        "TWITTER_ACCESS_TOKEN_SECRET",
    ]
    # AI provider keys are optional — only the selected provider's key is needed
    ai_keys = ["ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GOOGLE_GEMINI_API_KEY"]
    email_keys = ["EMAIL_SENDER", "EMAIL_SENDER_PASSWORD", "EMAIL_RECIPIENT"]

    missing = []
    creds = {}

    for key in required:
        val = os.environ.get(key, "").strip()
        if not val:
            missing.append(key)
        else:
            creds[key] = val

    # AI keys — collect all, validation happens later based on selected provider
    for key in ai_keys:
        val = os.environ.get(key, "").strip()
        creds[key] = val  # May be empty string

    # Email credentials are optional — log warning if absent but don't abort
    for key in email_keys:
        val = os.environ.get(key, "").strip()
        creds[key] = val  # May be empty string

    if missing:
        logger.error(
            f"Missing required environment variables: {', '.join(missing)}\n"
            "  In GitHub Actions: Settings → Secrets and variables → Actions\n"
            "  Locally: copy .env.example to .env and fill in values"
        )
        sys.exit(2)

    has_email = all(creds.get(k) for k in email_keys)
    if not has_email:
        missing_email = [k for k in email_keys if not creds.get(k)]
        logger.warning(
            f"Email credentials not fully configured ({', '.join(missing_email)}). "
            "Confirmation emails will be skipped."
        )

    return creds


# ---------------------------------------------------------------------------
# Main orchestration
# ---------------------------------------------------------------------------
def main() -> int:
    """Run the full tweet pipeline. Returns exit code."""

    # --- Load config and credentials ---
    config = load_config()
    handle = config.get("account_handle", "@UnknownHandle")
    handle_name = handle.lstrip("@")
    tz_offset = config.get("timezone_offset_hours", 4)
    local_tz = timezone(timedelta(hours=tz_offset))

    timestamp_local = datetime.now(local_tz).strftime("%A, %d %B %Y at %I:%M %p")
    dry_run = os.environ.get("DRY_RUN", "").lower() in ("1", "true", "yes")
    topic_override = os.environ.get("TOPIC_OVERRIDE", "").strip()

    if dry_run:
        logger.info("=" * 50)
        logger.info("DRY RUN MODE — tweet will NOT be posted")
        logger.info("=" * 50)

    creds = load_credentials()

    # Import modules here so missing deps produce clean errors after cred check
    from trends import fetch_finance_trend
    from tweet_generator import generate_tweet, select_cta
    from infographic_generator import generate_infographic
    from twitter_client import post_tweet
    from email_notifier import send_confirmation, send_failure_notification
    from trend2reels_sync import Trend2ReelsSync, extract_hashtags
    from history_manager import HistoryManager
    from content_vault import get_unique_seed

    sync = Trend2ReelsSync()
    history = HistoryManager()

    # --- Resolve AI provider from Trend2Reels settings ---
    PROVIDER_KEY_MAP = {
        "anthropic": "ANTHROPIC_API_KEY",
        "openai": "OPENAI_API_KEY",
        "google": "GOOGLE_GEMINI_API_KEY",
    }

    _AI_MODEL_ALIASES = {
        "anthropic": "anthropic",
        "claude": "anthropic",
        "claude (anthropic)": "anthropic",
        "openai": "openai",
        "gpt-4 (openai)": "openai",
        "gpt": "openai",
        "google": "google",
        "gemini": "google",
        "gemini (google)": "google",
        "google gemini": "google",
    }

    raw_provider = sync.get_setting("ai_provider", default="anthropic")
    ai_provider = _AI_MODEL_ALIASES.get(raw_provider.lower().strip(), "")
    if ai_provider not in PROVIDER_KEY_MAP:
        logger.warning(f"Unknown ai_provider '{raw_provider}', falling back to anthropic.")
        ai_provider = "anthropic"
    api_key_name = PROVIDER_KEY_MAP[ai_provider]
    ai_api_key = creds.get(api_key_name, "")
    if not ai_api_key:
        logger.error(
            f"No API key found for provider '{ai_provider}' (expected {api_key_name}). "
            "Set it in GitHub Secrets or .env."
        )
        sys.exit(2)
    logger.info(f"AI provider: {ai_provider}")

    sync.record_log(
        level="info",
        source="github-actions",
        message=f"{handle} tweet workflow run started",
        details_json={"dry_run": dry_run, "has_topic_override": bool(topic_override)},
    )

    # PERSONAS from config (with fallback)
    PERSONAS = config.get("personas", [
        "The Skeptic: Focuses on hidden traps, costs, and 'too good to be true' scenarios.",
        "The Math Geek: Uses raw numbers, ROI calculations, and spreadsheets to prove points.",
        "The Insider: Sounds like they have exclusive knowledge.",
        "The Provocateur: Takes strong, controversial stances. Challenges conventional wisdom.",
    ])

    # Pre-compute email availability so failure paths can also send alerts
    has_email_config = all(
        creds.get(k) for k in ["EMAIL_SENDER", "EMAIL_SENDER_PASSWORD", "EMAIL_RECIPIENT"]
    )

    # --- Step 1: Determine unique seed and persona ---
    if topic_override:
        seed_index = None
        topic = "Manual Override"
        seed_fact = topic_override
        seed_data = "See details below"
        topic_source = "Manual Override"
        logger.info(f"Using manual topic override: '{topic_override}'")
    else:
        used_indices = history.get_used_seed_indices()
        seed_index, seed = get_unique_seed(used_indices)

        if not seed:
            logger.error("CONTENT VAULT EXHAUSTED. Please add more seeds to content_vault.py.")
            sync.record_log(
                level="error",
                source="github-actions",
                message="Content Vault exhausted",
            )
            return 2

        topic, seed_fact, seed_data = seed
        topic_source = "Content Vault (Seed #" + str(seed_index) + ")"

    persona = random.choice(PERSONAS)

    # --- Step 1b: Select CTA strategy for this tweet ---
    cta_text, cta_type = select_cta(config)
    cta_label = f'"{cta_text}"' if cta_text else "None (content-only)"
    logger.info(f"Topic: '{topic}' | Fact: {seed_fact} | Persona: {persona.split(':')[0]} | CTA: {cta_label}")

    # --- Step 2: Generate unique tweet (Robust) ---
    logger.info(f"Generating tweet via {ai_provider}...")

    # Build system prompt from config
    system_prompt = config.get("system_prompt", f"You are {handle}. Write viral tweets.")

    tweet_text, infographic_spec = generate_tweet(
        topic=topic,
        seed_fact=seed_fact,
        seed_data=seed_data,
        persona=persona,
        config=config,
        provider=ai_provider,
        api_key=ai_api_key,
        recent_history=history.get_recent_tweets(5),
        cta_text=cta_text,
        cta_type=cta_type,
        system_prompt=system_prompt,
    )

    if not tweet_text:
        logger.error("All tweet generation attempts failed.")
        failure_reason = "AI API failed to return a valid/parsable tweet after all attempts."
        sync.record_tweet(
            tweet_text=f"[Generation failed] Topic: {topic}",
            status="failed",
            source="automation",
            topic=topic,
            error_message=failure_reason,
        )
        sync.record_log(
            level="error",
            source="github-actions",
            message="Tweet generation failed (exhausted attempts)",
            details_json={"topic": topic, "topic_source": topic_source},
        )
        write_summary(f"""## {handle} Bot — FAILED

**Time:** {timestamp_local}
**Topic:** {topic}
**Source:** {topic_source}
**Reason:** AI API failed to generate a valid tweet (Check logs for JSON parsing errors).
""")
        return 2

    # Double check similarity but don't hard fail if the seed is different
    if history.is_too_similar(tweet_text):
        logger.warning("Generated tweet shows similarity to recent history, but proceeding as seed is unique.")

    # --- Step 3: Generate infographic image ---
    logger.info("Generating infographic image...")
    infographic_path = generate_infographic(
        infographic_spec=infographic_spec,
        fallback_topic=topic,
        handle=handle,
    )

    if infographic_path:
        logger.info(f"Infographic ready: {infographic_path}")
    else:
        logger.warning("Infographic generation failed. Will post tweet without image.")

    # --- Step 4: Post to Twitter ---
    logger.info("Posting tweet to Twitter/X...")
    tweet_id = post_tweet(
        tweet_text=tweet_text,
        api_key=creds["TWITTER_API_KEY"],
        api_secret=creds["TWITTER_API_SECRET"],
        access_token=creds["TWITTER_ACCESS_TOKEN"],
        access_token_secret=creds["TWITTER_ACCESS_TOKEN_SECRET"],
        image_path=infographic_path,
        dry_run=dry_run,
    )

    if not tweet_id:
        failure_reason = "Twitter API rejected tweet post."
        sync.record_tweet(
            tweet_text=tweet_text,
            status="failed",
            source="automation",
            topic=topic,
            hashtags=extract_hashtags(tweet_text),
            error_message=failure_reason,
            ai_prompt=f"topic={topic}; seed={seed_fact}; persona={persona}",
        )
        sync.record_log(
            level="error",
            source="github-actions",
            message="Twitter post failed",
            details_json={"topic": topic, "topic_source": topic_source, "dry_run": dry_run},
        )
        if has_email_config:
            send_failure_notification(
                error_reason=failure_reason,
                step_name="Twitter Post",
                topic=topic,
                topic_source=topic_source,
                sender_email=creds["EMAIL_SENDER"],
                sender_password=creds["EMAIL_SENDER_PASSWORD"],
                recipient_email=creds["EMAIL_RECIPIENT"],
                handle=handle,
                handle_name=handle_name,
            )
        write_summary(f"""## {handle} Bot — FAILED

**Time:** {timestamp_local}
**Topic:** {topic} ({topic_source})
**Tweet ({len(tweet_text)}/280 chars):**
> {tweet_text}
**Reason:** Twitter API post failed. Check logs.
""")
        return 2

    # --- Add successful tweet to history ---
    history.add_entry(topic, tweet_text, seed_index=seed_index)

    # --- Step 5: Send confirmation email ---
    tweet_url = (
        f"https://twitter.com/i/web/status/{tweet_id}"
        if tweet_id != "dry_run_tweet_id_00000000"
        else "N/A (dry run)"
    )

    if dry_run:
        sync.record_log(
            level="info",
            source="github-actions",
            message="Dry run completed (tweet not posted)",
            details_json={"topic": topic, "topic_source": topic_source},
        )
    else:
        posted_at_utc = datetime.now(timezone.utc).isoformat()
        sync.record_tweet(
            tweet_text=tweet_text,
            status="posted",
            source="automation",
            topic=topic,
            hashtags=extract_hashtags(tweet_text),
            posted_at=posted_at_utc,
            twitter_tweet_id=tweet_id,
            twitter_url=tweet_url,
            ai_prompt=f"topic={topic}; seed={seed_fact}; persona={persona}",
        )
        sync.record_log(
            level="info",
            source="github-actions",
            message="Tweet posted successfully via GitHub cron",
            details_json={
                "topic": topic,
                "topic_source": topic_source,
                "tweet_id": tweet_id,
                "tweet_url": tweet_url,
            },
        )

    email_sent = False

    if has_email_config and not dry_run:
        logger.info("Sending confirmation email...")
        email_sent = send_confirmation(
            topic=topic,
            topic_source=topic_source,
            tweet_text=tweet_text,
            tweet_id=tweet_id,
            sender_email=creds["EMAIL_SENDER"],
            sender_password=creds["EMAIL_SENDER_PASSWORD"],
            recipient_email=creds["EMAIL_RECIPIENT"],
            infographic_path=infographic_path,
            handle=handle,
            handle_name=handle_name,
        )
    elif dry_run:
        logger.info("[DRY RUN] Skipping email notification.")
    else:
        logger.info("Email credentials not configured. Skipping notification.")

    # --- Step 6: Write job summary ---
    status_label = "SUCCESS (dry run)" if dry_run else "SUCCESS"
    infographic_note = "Yes" if infographic_path else "No (generation failed)"
    email_note = "Sent" if email_sent else ("Skipped (dry run)" if dry_run else "Skipped or failed — check logs")

    write_summary(f"""## {handle} Bot — {status_label}

| Field | Value |
|---|---|
| **Time** | {timestamp_local} |
| **Topic source** | {topic_source} |
| **Topic** | {topic} |
| **Tweet length** | {len(tweet_text)} / 280 chars |
| **Infographic** | {infographic_note} |
| **Tweet ID** | {tweet_id} |
| **Tweet URL** | {tweet_url} |
| **Email sent** | {email_note} |

### Tweet Content

> {tweet_text}
""")

    logger.info("=" * 50)
    logger.info(f"Run complete. Tweet ID: {tweet_id}")
    logger.info(f"View at: {tweet_url}")
    logger.info("=" * 50)

    return 0


if __name__ == "__main__":
    sys.exit(main())
