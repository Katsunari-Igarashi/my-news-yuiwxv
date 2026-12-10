#!/usr/bin/env python3
"""公開用の静的サイトを site/ に書き出す（GitHub Actions から定期実行）"""
import json
import shutil

from server import PUBLIC, ROOT, build_payload, load_config

OUT = ROOT / "site"


def main():
    payload = build_payload(load_config())
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(PUBLIC, OUT)
    (OUT / "news.json").write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(payload['items'])} items, {len(payload['errors'])} feed errors")
    for e in payload["errors"]:
        print("  失敗:", e["feed"], e["error"])


if __name__ == "__main__":
    main()
