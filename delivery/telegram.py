import asyncio
import html
import re
import telegram
from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
from utils.text import split_text

MAX_TELEGRAM_MESSAGE_LEN = 3900


def clean_telegram_text(text: str) -> str:
    """Strip raw source hashes like (src_8f5433ebce) to keep Telegram briefs elegant and prevent broken entity errors."""
    if not text:
        return ""
    cleaned = re.sub(r"[\(\[]?\s*(?:Source(?:\s*ID)?:?\s*)?src_[a-fA-F0-9_-]+\s*[\)\]]?", "", text)
    cleaned = re.sub(r"\s+([.,;:!?])", r"\1", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    return cleaned


def markdown_to_safe_html(text: str) -> str:
    """
    Convert markdown bold, italic, and inline code to Telegram-compatible HTML,
    safely escaping HTML special characters (&, <, >) to avoid parse errors.
    """
    if not text:
        return ""

    # First, HTML-escape everything
    escaped = html.escape(text)

    # Convert code blocks ```text``` -> <pre>text</pre>
    escaped = re.sub(r"```([\s\S]*?)```", r"<pre>\1</pre>", escaped)

    # Convert inline code `text` -> <code>text</code>
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)

    # Convert bold *text* -> <b>text</b> (avoid matching single asterisks)
    escaped = re.sub(r"\*([^\*\n]+)\*", r"<b>\1</b>", escaped)

    # Convert italic _text_ -> <i>text</i> (only when preceded/followed by non-alphanumeric to avoid snake_case)
    escaped = re.sub(r"(?<!\w)_([^_]+)_(?!\w)", r"<i>\1</i>", escaped)

    return escaped


async def _send_chunk(bot: telegram.Bot, chunk: str) -> bool:
    """Send a single chunk with HTML formatting, falling back to plain text, and handling rate limits."""
    html_chunk = markdown_to_safe_html(chunk)

    for _attempt in range(3):
        try:
            await bot.send_message(
                chat_id=TELEGRAM_CHAT_ID,
                text=html_chunk,
                parse_mode="HTML",
            )
            return True
        except telegram.error.RetryAfter as err:
            wait_time = max(int(err.retry_after), 1) + 1
            print(f"  [telegram] Rate limited. Retrying after {wait_time}s...")
            await asyncio.sleep(wait_time)
        except Exception as e:
            print(f"  [telegram] HTML parse error ({e}), falling back to plain text...")
            try:
                await bot.send_message(chat_id=TELEGRAM_CHAT_ID, text=chunk)
                return True
            except telegram.error.RetryAfter as retry_err:
                wait_time = max(int(retry_err.retry_after), 1) + 1
                await asyncio.sleep(wait_time)
            except Exception as final_err:
                print(f"  [telegram] send failed: {final_err}")
                return False
    print("  [telegram] send failed after max retries")
    return False


async def _send(text: str) -> bool:
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print("  [telegram] skipped: TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID is not configured")
        return False

    formatted_text = clean_telegram_text(text)
    chunks = split_text(formatted_text, MAX_TELEGRAM_MESSAGE_LEN)

    request = telegram.request.HTTPXRequest(connection_pool_size=8, connect_timeout=15, read_timeout=30)
    all_ok = True
    async with telegram.Bot(token=TELEGRAM_BOT_TOKEN, request=request) as bot:
        for chunk in chunks:
            if not await _send_chunk(bot, chunk):
                all_ok = False
    return all_ok


def send_report(text: str) -> bool:
    try:
        try:
            asyncio.get_running_loop()
            has_running_loop = True
        except RuntimeError:
            has_running_loop = False

        if has_running_loop:
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                ok = bool(pool.submit(asyncio.run, _send(text)).result())
        else:
            ok = bool(asyncio.run(_send(text)))

        if ok:
            print("  [telegram] report sent")
        else:
            print("  [telegram] report NOT sent (delivery incomplete or skipped)")
        return ok
    except Exception as e:
        print(f"  [telegram] failed: {e}")
        return False
