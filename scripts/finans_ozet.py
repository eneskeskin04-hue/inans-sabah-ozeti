import html
import os
import re
import sys
from datetime import datetime, timedelta, timezone

import feedparser
import requests

FEEDS = [
    ("Bloomberg HT", "https://www.bloomberght.com/rss"),
    ("AA Ekonomi", "https://www.aa.com.tr/tr/rss/default?cat=ekonomi"),
    ("Investing.com TR", "https://tr.investing.com/rss/news.rss"),
    ("Haberturk Ekonomi", "https://www.haberturk.com/rss/kategori/ekonomi.xml"),
    ("Sabah Ekonomi", "https://www.sabah.com.tr/rss/ekonomi.xml"),
]

MAX_ITEMS_PER_FEED = 5
GEMINI_MODEL = "gemini-2.5-flash"


def strip_html(text):
    text = re.sub(r"<[^>]+>", "", text or "")
    return html.unescape(text).strip()


def fetch_feed(name, url):
    items = []
    try:
        parsed = feedparser.parse(url)
        for entry in parsed.entries[:MAX_ITEMS_PER_FEED]:
            title = strip_html(entry.get("title", ""))
            snippet = strip_html(entry.get("summary", entry.get("description", "")))[:300]
            if title:
                items.append({"title": title, "snippet": snippet})
    except Exception as exc:
        print(f"[UYARI] {name} feed alinamadi: {exc}", file=sys.stderr)
    return items


def build_prompt():
    istanbul_now = datetime.now(timezone(timedelta(hours=3)))
    tarih = istanbul_now.strftime("%d %B %Y")
    lines = [f"{tarih} tarihli finans haberleri:\n"]
    any_items = False
    for name, url in FEEDS:
        items = fetch_feed(name, url)
        if not items:
            continue
        any_items = True
        lines.append(f"### {name}")
        for it in items:
            line = f"- {it['title']}"
            if it["snippet"]:
                line += f" — {it['snippet']}"
            lines.append(line)
        lines.append("")
    if not any_items:
        raise RuntimeError("Hicbir RSS kaynagindan haber alinamadi.")
    lines.append(
        "\nGorev: Yukaridaki basliklardan yola cikarak Turkiye ve kuresel piyasalar icin "
        "sabah ozeti hazirla.\n"
        "Cikti formati:\n"
        "- Kisa madde madde en onemli 6-10 gelisme (BIST, doviz, altin, faiz/TCMB, kuresel "
        "piyasalar, sirket haberleri gibi kategorilere gore grupla)\n"
        "- En altta 2-3 cumlelik genel ozet/yorum paragrafi\n"
        "Sadece Turkce yaz, kaynak listesi ekleme, emoji kullanma, kisa ve oz ol."
    )
    return "\n".join(lines)


def call_gemini(prompt_text, api_key):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    resp = requests.post(
        url,
        params={"key": api_key},
        json={"contents": [{"parts": [{"text": prompt_text}]}]},
        timeout=60,
    )
    resp.raise_for_status()
    data = resp.json()
    try:
        return data["candidates"][0]["content"]["parts"][0]["text"].strip()
    except (KeyError, IndexError) as exc:
        raise RuntimeError(f"Gemini yaniti beklenmedik formatta: {data}") from exc


def send_telegram(text, bot_token, chat_id):
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    max_len = 4000
    chunks = [text[i:i + max_len] for i in range(0, len(text), max_len)] or [text]
    for chunk in chunks:
        resp = requests.post(url, json={"chat_id": chat_id, "text": chunk}, timeout=30)
        resp.raise_for_status()


def main():
    gemini_key = os.environ["GEMINI_API_KEY"]
    bot_token = os.environ["TELEGRAM_BOT_TOKEN"]
    chat_id = os.environ["TELEGRAM_CHAT_ID"]

    prompt_text = build_prompt()
    summary = call_gemini(prompt_text, gemini_key)
    send_telegram(summary, bot_token, chat_id)
    print("Ozet basariyla gonderildi.")


if __name__ == "__main__":
    main()
