#!/usr/bin/env python3
"""My News — 自分の好みでニュースを並べるWebアプリ（Python標準ライブラリのみ）

ローカル確認:  python3 server.py   →  http://127.0.0.1:8787
公開用ビルド:  python3 build.py    →  site/ （GitHub Actions が定期実行）
"""
import json
import re
import threading
import time
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone
from html import unescape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT / "config.json"
PUBLIC = ROOT / "public"

UA = "Mozilla/5.0 (Macintosh) MyNewsReader/1.0"
_lock = threading.Lock()
_cache = {"at": 0.0}


# ---------- 設定・フィードバック ----------

def load_config():
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


# ---------- RSS取得・解析 ----------

def _strip(tag):
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _text(el, *names):
    for child in el:
        if _strip(child.tag) in names:
            if _strip(child.tag) == "link" and child.get("href"):
                return child.get("href")
            if child.text:
                return child.text.strip()
    return ""


def _parse_date(s):
    if not s:
        return None
    try:
        d = parsedate_to_datetime(s)
    except (TypeError, ValueError):
        try:
            d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d


def _clean(html):
    t = re.sub(r"<[^>]+>", " ", unescape(html or ""))
    return re.sub(r"\s+", " ", t).strip()


def fetch_feed(feed):
    req = urllib.request.Request(feed["url"], headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=12) as r:
        raw = r.read()
    root = ET.fromstring(raw)
    items = []
    for el in root.iter():
        if _strip(el.tag) not in ("item", "entry"):
            continue
        title = _clean(_text(el, "title"))
        link = _text(el, "link")
        if not title or not link:
            continue
        source = feed["name"]
        if feed["name"].startswith("Google News"):
            src = _text(el, "source")
            if src:
                source = src
                title = re.sub(r"\s+-\s+" + re.escape(src) + r"$", "", title)
        date = _parse_date(_text(el, "pubDate", "date", "published", "updated"))
        items.append({
            "title": title,
            "link": link,
            "summary": _clean(_text(el, "description", "summary", "encoded"))[:160],
            "source": source,
            "feed": feed["name"],
            "feed_bonus": feed.get("bonus", 0),
            "date": date.isoformat() if date else None,
        })
    return items


def fetch_all(cfg):
    items, errors = [], []
    with ThreadPoolExecutor(max_workers=8) as ex:
        futures = {ex.submit(fetch_feed, f): f for f in cfg["feeds"]}
        for fut, f in futures.items():
            try:
                items.extend(fut.result())
            except Exception as e:  # noqa: BLE001 — 1媒体の失敗で全体を止めない
                errors.append({"feed": f["name"], "error": str(e)[:120]})
    # タイトル重複を除去（Google Newsと媒体RSSで同じ記事が来る）
    seen, uniq = set(), []
    for it in items:
        key = re.sub(r"\W", "", it["title"])[:40]
        if key in seen:
            continue
        seen.add(key)
        uniq.append(it)
    return uniq, errors


# ---------- 記事データ（採点はブラウザ側） ----------

def _kw_regex(kw):
    if re.fullmatch(r"[A-Za-z0-9&]+", kw):
        return re.compile(r"(?<![A-Za-z])" + re.escape(kw) + r"(?![A-Za-z])", re.I)
    return re.compile(re.escape(kw))


def build_payload(cfg):
    """RSSを取得し、ブラウザで採点するためのキーワード一致情報を付けて返す。
    学習（👍👎🔖）はブラウザの localStorage にあり、採点もブラウザで行う。"""
    items, errors = fetch_all(cfg)
    cats = [(name, [(k, _kw_regex(k)) for k in c["keywords"]]) for name, c in cfg["categories"].items()]
    fmt = [_kw_regex(k) for k in cfg["format_bonus"]["keywords"]]
    mutes = [_kw_regex(k) for k in cfg.get("mute_keywords", [])]
    out = []
    for it in items:
        text = it["title"] + " " + it["summary"]
        hits = {}
        for name, pats in cats:
            hit = [k for k, p in pats if p.search(text)]
            if hit:
                hits[name] = hit
        out.append({
            "title": it["title"], "link": it["link"], "summary": it["summary"],
            "source": it["source"], "date": it["date"], "fb": it["feed_bonus"],
            "cats": hits,
            "fmt": 1 if any(p.search(it["title"]) for p in fmt) else 0,
            "mute": 1 if any(p.search(it["title"]) for p in mutes) else 0,
        })
    return {
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "errors": errors,
        "items": out,
        "categories": {n: {"weight": c["weight"], "keywords": c["keywords"]} for n, c in cfg["categories"].items()},
        "format_weight": cfg["format_bonus"]["weight"],
    }


def get_news(force=False):
    cfg = load_config()
    with _lock:
        fresh = time.time() - _cache["at"] < cfg.get("cache_minutes", 15) * 60
        if force or not fresh or not _cache.get("payload"):
            _cache.update(at=time.time(), payload=build_payload(cfg))
        return _cache["payload"]


# ---------- HTTP（ローカル確認用） ----------

class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            return self._send(200, (PUBLIC / "index.html").read_bytes(), "text/html; charset=utf-8")
        if path == "/news.json":
            return self._send(200, get_news(force="refresh=1" in self.path))
        f = PUBLIC / path.lstrip("/")
        if path.count("/") == 1 and f.is_file():
            ctype = {".txt": "text/plain; charset=utf-8", ".json": "application/json",
                     ".png": "image/png", ".webmanifest": "application/manifest+json"}.get(f.suffix, "application/octet-stream")
            return self._send(200, f.read_bytes(), ctype)
        self._send(404, {"error": "not found"})

    def log_message(self, fmt, *args):
        pass


def main():
    port = load_config().get("port", 8787)
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"My News: http://127.0.0.1:{port}")
    srv.serve_forever()


if __name__ == "__main__":
    main()
