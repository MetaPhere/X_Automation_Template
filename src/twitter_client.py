"""
twitter_client.py - Post tweets with optional image via Twitter/X API.

Uses tweepy v2 (Client) for text posts and tweepy v1.1 API (for media upload).
Media upload is still required through the v1.1 endpoint even for v2 tweet posts.

Authentication: OAuth 1.0a User Context (required for posting and media upload).
"""

import logging
from typing import Optional

import tweepy

logger = logging.getLogger(__name__)


def _upload_media(
    image_path: str,
    api_key: str,
    api_secret: str,
    access_token: str,
    access_token_secret: str,
) -> Optional[str]:
    """
    Upload an image to Twitter using the v1.1 media upload endpoint.

    Returns:
        media_id string on success, None on failure.
    """
    try:
        auth = tweepy.OAuth1UserHandler(
            consumer_key=api_key,
            consumer_secret=api_secret,
            access_token=access_token,
            access_token_secret=access_token_secret,
        )
        api = tweepy.API(auth)
        media = api.media_upload(filename=image_path)
        media_id = str(media.media_id)
        logger.info(f"Media uploaded successfully. media_id={media_id}")
        return media_id
    except tweepy.TweepyException as e:
        logger.error(f"Media upload failed: {e}")
        return None
    except Exception as e:
        logger.error(f"Unexpected error during media upload: {type(e).__name__}: {e}")
        return None


def post_tweet(
    tweet_text: str,
    api_key: str,
    api_secret: str,
    access_token: str,
    access_token_secret: str,
    image_path: Optional[str] = None,
    dry_run: bool = False,
) -> Optional[str]:
    """
    Post a tweet to Twitter/X.

    Returns:
        tweet_id string on success, None on failure.
        In dry_run mode, returns "dry_run_tweet_id_00000000".
    """
    if dry_run:
        logger.info("[DRY RUN] Tweet would be posted:")
        logger.info(f"  Text ({len(tweet_text)} chars): {tweet_text[:100]}...")
        logger.info(f"  Image: {image_path or 'None'}")
        return "dry_run_tweet_id_00000000"

    try:
        client = tweepy.Client(
            consumer_key=api_key,
            consumer_secret=api_secret,
            access_token=access_token,
            access_token_secret=access_token_secret,
        )

        media_ids = None
        if image_path:
            media_id = _upload_media(
                image_path=image_path,
                api_key=api_key,
                api_secret=api_secret,
                access_token=access_token,
                access_token_secret=access_token_secret,
            )
            if media_id:
                media_ids = [media_id]
            else:
                logger.warning("Media upload failed. Posting tweet without image.")

        response = client.create_tweet(text=tweet_text, media_ids=media_ids)

        if response and response.data:
            tweet_id = str(response.data["id"])
            logger.info(f"Tweet posted successfully! tweet_id={tweet_id}")
            return tweet_id
        else:
            logger.error(f"Twitter API returned unexpected response: {response}")
            return None

    except tweepy.TweepyException as e:
        logger.error(f"Twitter API error: {e}")
        return None
    except Exception as e:
        logger.error(f"Unexpected error posting tweet: {type(e).__name__}: {e}")
        return None
