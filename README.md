# deepnetworknews-ai

Bilingual Hindi + English AI News Generator using the Gemini API (`gemini-3.5-flash-lite`).

## Features

- **7 News Categories:**
  - Financial
  - Political
  - Social
  - Global
  - Technology
  - Hindi
  - English
- **Bilingual Reporting:** Generates structured daily news briefings in both **English** and **Hindi** (Devanagari) for each category.
- **Cover Images:** Automatically generates 1200x630 PNG cover images per category using Pillow (`PIL`) with category badges, date, tagline, and AI-extracted headlines.
- **Automated Daily Workflow:** Runs via GitHub Actions (`Daily Bilingual News Bot`) and optionally sends summary alerts to Telegram.

## Required & Optional Secrets

Configure the following in **Settings -> Secrets and variables -> Actions**:

- `GEMINI_API_KEY` *(Required)*: Google Gemini API key used by `generate_news.py`.
- `TELEGRAM_BOT_TOKEN` *(Optional)*: Telegram Bot token for sending daily news alerts.
- `TELEGRAM_CHAT_ID` *(Optional)*: Telegram Chat ID where alerts are delivered.
