import os
import re
import textwrap
import time
from datetime import datetime, timezone

import feedparser
import requests
from google import genai
from PIL import Image, ImageDraw, ImageFont

CATEGORIES = {
    "Financial": {
        "feeds": [
            "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
            "https://feeds.bbci.co.uk/news/business/rss.xml",
            "https://www.livemint.com/rss/markets",
        ],
        "colors": ((13, 38, 34), (16, 185, 129), (236, 253, 245)),
        "tagline": "MARKETS • ECONOMY • POLICY",
    },
    "Political": {
        "feeds": [
            "https://www.thehindu.com/news/national/feeder/default.rss",
            "https://feeds.bbci.co.uk/news/politics/rss.xml",
            "https://indianexpress.com/section/political-pulse/feed/",
        ],
        "colors": ((24, 24, 48), (239, 68, 68), (248, 250, 252)),
        "tagline": "GOVERNANCE • ELECTIONS • PARLIAMENT",
    },
    "Social": {
        "feeds": [
            "https://www.thehindu.com/society/feeder/default.rss",
            "https://www.downtoearth.org.in/rss",
            "https://feeds.bbci.co.uk/news/education/rss.xml",
        ],
        "colors": ((19, 42, 56), (245, 158, 11), (240, 249, 255)),
        "tagline": "SOCIETY • HEALTH • ENVIRONMENT",
    },
    "Global": {
        "feeds": [
            "https://feeds.bbci.co.uk/news/world/rss.xml",
            "https://www.aljazeera.com/xml/rss/all.xml",
            "https://feeds.npr.org/1004/rss.xml",
        ],
        "colors": ((17, 24, 39), (6, 182, 212), (241, 245, 249)),
        "tagline": "WORLD AFFAIRS • DIPLOMACY • GEOPOLITICS",
    },
    "Technology": {
        "feeds": [
            "https://techcrunch.com/feed/",
            "https://feeds.arstechnica.com/arstechnica/index",
            "https://www.theverge.com/rss/index.xml",
        ],
        "colors": ((15, 23, 42), (59, 130, 246), (239, 246, 255)),
        "tagline": "AI • INNOVATION • CYBERSECURITY",
    },
    "Hindi": {
        "feeds": [
            "https://feeds.bbci.co.uk/hindi/rss.xml",
            "https://navbharattimes.indiatimes.com/rssfeedsdefault.cms",
            "https://www.amarujala.com/rss/breaking-news.xml",
        ],
        "colors": ((44, 24, 16), (249, 115, 22), (255, 247, 237)),
        "tagline": "HINDI DESK • NATIONAL & REGIONAL",
    },
    "English": {
        "feeds": [
            "https://www.thehindu.com/news/feeder/default.rss",
            "https://indianexpress.com/feed/",
            "https://feeds.bbci.co.uk/news/rss.xml",
        ],
        "colors": ((23, 37, 84), (99, 102, 241), (238, 242, 255)),
        "tagline": "ENGLISH DESK • TOP HEADLINES",
    },
}

MAX_GENERATE_CONTENT_ATTEMPTS = 5
INITIAL_RETRY_DELAY_SECONDS = 1
MAX_RETRY_DELAY_SECONDS = 16


def is_dry_run():
    return os.environ.get("DRY_RUN", "").strip().lower() in ("1", "true", "yes", "on")


def _is_retryable_gemini_error(error):
    code = getattr(error, "code", None)
    if code in (429, 503):
        return True

    status = str(getattr(error, "status", "")).upper()
    if status in ("UNAVAILABLE", "RESOURCE_EXHAUSTED", "TOO_MANY_REQUESTS"):
        return True

    message = str(error).upper()
    return any(
        marker in message
        for marker in (
            "503 UNAVAILABLE",
            "429 RESOURCE_EXHAUSTED",
            "429 TOO_MANY_REQUESTS",
            "RATE LIMIT",
        )
    )


def generate_content_with_retry(client, prompt):
    for attempt in range(MAX_GENERATE_CONTENT_ATTEMPTS):
        try:
            return client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=prompt,
            )
        except Exception as exc:
            if (
                attempt == MAX_GENERATE_CONTENT_ATTEMPTS - 1
                or not _is_retryable_gemini_error(exc)
            ):
                raise

            delay = min(
                INITIAL_RETRY_DELAY_SECONDS * (2**attempt),
                MAX_RETRY_DELAY_SECONDS,
            )
            print(
                f"[WARN] Gemini request failed with a retryable error; "
                f"retrying in {delay}s ({attempt + 1}/"
                f"{MAX_GENERATE_CONTENT_ATTEMPTS - 1} retries)."
            )
            time.sleep(delay)


def fetch_rss_items(feed_urls, max_items=5):
    items = []
    seen_titles = set()
    headers = {"User-Agent": "DeepNetworkNewsAI/1.0"}

    for url in feed_urls:
        try:
            resp = requests.get(url, timeout=10, headers=headers)
            resp.raise_for_status()
            parsed = feedparser.parse(resp.content)
            for entry in parsed.entries:
                title = (entry.get("title") or "").strip()
                if not title or title in seen_titles:
                    continue
                seen_titles.add(title)
                raw_summary = entry.get("summary") or entry.get("description") or ""
                clean_summary = re.sub(r"<[^>]+>", " ", raw_summary)
                clean_summary = re.sub(r"\s+", " ", clean_summary).strip()[:240]
                link = (entry.get("link") or "").strip()
                items.append({"title": title, "summary": clean_summary, "link": link})
                if len(items) >= max_items:
                    return items
        except Exception as exc:
            print(f"[WARN] Failed to fetch RSS {url}: {exc}")
    return items


def load_font(size, bold=False):
    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
    )
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    return ImageFont.load_default()


def generate_cover_image(category, headline, today, output_dir):
    os.makedirs(output_dir, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", category.lower()).strip("-")
    image_path = os.path.join(output_dir, f"{slug}.png")

    cfg = CATEGORIES[category]
    bg_color, accent_color, text_color = cfg["colors"]
    tagline = cfg["tagline"]

    width, height = 1200, 630
    img = Image.new("RGB", (width, height), color=bg_color)
    draw = ImageDraw.Draw(img)

    # Top accent bar and subtle side stripe
    draw.rectangle([(0, 0), (width, 14)], fill=accent_color)
    draw.rectangle([(0, 0), (14, height)], fill=accent_color)

    font_badge = load_font(28, bold=True)
    font_meta = load_font(22, bold=False)
    font_title = load_font(48, bold=True)
    font_footer = load_font(22, bold=True)

    # Category badge
    badge_text = f"  {category.upper()}  "
    draw.rectangle([(70, 65), (70 + len(badge_text) * 18, 115)], fill=accent_color)
    draw.text((78, 74), badge_text.strip(), fill=(255, 255, 255), font=font_badge)

    # Date & Tagline
    draw.text((70, 140), f"{today}  |  {tagline}", fill=accent_color, font=font_meta)

    # Wrapped headline (ASCII-safe fallback for crisp card rendering)
    safe_headline = headline.encode("ascii", "ignore").decode("ascii").strip()
    if not safe_headline:
        safe_headline = f"{category} Daily Briefing & Analysis"
    wrapped = textwrap.wrap(safe_headline, width=38)[:4]

    y_pos = 215
    for line in wrapped:
        draw.text((70, y_pos), line, fill=text_color, font=font_title)
        y_pos += 66

    # Footer
    draw.line([(70, 535), (1130, 535)], fill=accent_color, width=2)
    draw.text((70, 555), "DEEPNETWORK NEWS AI  •  HUMAN-STYLE BILINGUAL DESK", fill=text_color, font=font_footer)

    img.save(image_path, format="PNG")
    return image_path


def analyze_category(client, category, items, today):
    if items:
        feed_context = "\n".join(
            f"- {item['title']} | {item['summary']} ({item['link']})"
            for item in items
        )
    else:
        feed_context = f"No live RSS items retrieved for {category} on {today}. Provide a grounded editorial briefing on current ongoing developments in {category}."

    prompt = f"""You are a seasoned investigative journalist and policy/market analyst writing for a bilingual newsroom on {today}.
Category: {category}

Source RSS Dispatches:
{feed_context}

Writing Rules:
1. Write like an experienced human reporter and analyst—sharp, grounded, and natural.
2. NEVER use robotic AI clichés or filler phrases (avoid: "In conclusion", "Delve into", "Tapestry", "It is worth noting", "In today's fast-paced world", "Game-changer", "निष्कर्ष के तौर पर", "यह ध्यान देने योग्य है", "तेज़ी से बदलती दुनिया").
3. Structure both language versions cleanly with:
   - A sharp editorial headline
   - Concise lede (what happened and why it matters right now)
   - **Background & Context** (पृष्ठभूमि और संदर्भ)
   - **Impact & Key Takeaways** (प्रभाव और मुख्य निष्कर्ष)
4. First line of your output MUST be exactly:
COVER_HEADLINE: <6 to 10 word punchy English headline suitable for a news cover card>

Then provide:
### English Report
(Your human-style English report & analysis)

### हिंदी रिपोर्ट
(Your natural, idiomatic Hindi journalism in Devanagari—do not translate word-for-word; write as a native Hindi editor would)
"""

    response = generate_content_with_retry(client, prompt)
    raw_text = (response.text or "").strip()

    cover_headline = f"{category} Briefing: Key Developments"
    body_lines = []
    for line in raw_text.splitlines():
        if line.strip().startswith("COVER_HEADLINE:"):
            extracted = line.split("COVER_HEADLINE:", 1)[1].strip()
            if extracted:
                cover_headline = extracted
        else:
            body_lines.append(line)

    return cover_headline, "\n".join(body_lines).strip()


def send_telegram_alert(today, highlights):
    if is_dry_run():
        print("[INFO] Dry run enabled; skipping Telegram alert.")
        return

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print("[INFO] Telegram secrets not configured; skipping alert.")
        return

    lines = [f"DeepNetwork News AI — {today}", ""]
    for category, headline in highlights:
        lines.append(f"• {category}: {headline}")

    message = "\n".join(lines)[:4000]
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    try:
        resp = requests.post(
            url,
            json={
                "chat_id": chat_id,
                "text": message,
                "disable_web_page_preview": True,
            },
            timeout=15,
        )
        resp.raise_for_status()
        print("[INFO] Telegram alert sent successfully.")
    except Exception as exc:
        print(f"[WARN] Failed to send Telegram alert: {exc}")


def generate_bilingual_news():
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY environment variable is not set.")

    client = genai.Client(api_key=api_key)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    os.makedirs("news", exist_ok=True)
    assets_dir = os.path.join("assets", "news", today)
    os.makedirs(assets_dir, exist_ok=True)

    sections = [
        f"# Daily Bilingual News & Analysis ({today})\n",
        "_Curated from live RSS feeds across 7 desks with human-style English & Hindi reporting._\n",
    ]
    highlights = []

    for category, cfg in CATEGORIES.items():
        print(f"[INFO] Processing category: {category}")
        items = fetch_rss_items(cfg["feeds"], max_items=5)
        cover_headline, analysis_md = analyze_category(client, category, items, today)
        image_path = generate_cover_image(category, cover_headline, today, assets_dir)
        rel_image_path = f"../{image_path.replace(os.sep, '/')}"

        sections.append(f"---\n\n## {category}\n")
        sections.append(f"![{category} Cover]({rel_image_path})\n")
        sections.append(f"{analysis_md}\n")

        if items:
            sources_md = "\n".join(
                f"- [{it['title']}]({it['link']})" if it["link"] else f"- {it['title']}"
                for it in items
            )
            sections.append(f"\n**Sources:**\n{sources_md}\n")

        highlights.append((category, cover_headline))

    output_path = os.path.join("news", f"{today}.md")
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(sections))

    print(f"[INFO] News generated and saved to {output_path}")
    send_telegram_alert(today, highlights)


if __name__ == "__main__":
    generate_bilingual_news()
