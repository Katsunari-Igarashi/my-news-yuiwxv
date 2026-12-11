# My News

NewsPicksのPICK履歴から分析した好みで、複数媒体のRSSを並べ替えるWebアプリ。Python標準ライブラリのみで動き、有料APIは使いません。

## しくみ

- `build.py` がRSSを取得し、`site/`（`index.html` + `news.json`）を書き出す
- GitHub Actions（`.github/workflows/build.yml`）が30分ごとに `build.py` を実行し、GitHub Pages に公開
- 👍 / 👎 / 🔖 と既読は **各端末のブラウザ（localStorage）** に保存され、採点もブラウザで行う
- 検索エンジン除け: 全ページに `noindex`

## ローカルで確認

```bash
cd "/Users/katsu/Library/Mobile Documents/com~apple~CloudDocs/Claude Master/my-news" && python3 server.py
```

http://127.0.0.1:8787 を開く（ローカルでは15分キャッシュで都度取得）。

## 使い方

- **おすすめ**: 3日以内の記事を好みのスコア順（古さは1日あたり -2 点。関連の薄い記事は非表示、チェックで切替）
- **新着**: 時系列
- **あとで読む**: 🔖や👍した記事（期限なしで保持）。未読／既読／アーカイブで管理し、タブの数字はアーカイブ以外の件数
- 👍 / 👎 / 🔖: 記事に含まれるキーワードと媒体の重みを学習（🔖は👍の半分の強さの好反応）。👍は「あとで読む」にも入る
- 押しても一覧の並びは変わらず、「更新」を押したときに学習を反映して並べ直す（👍👎した記事はおすすめから外れる）
- 「更新」: 最新の `news.json` を読み直す
- ⚙︎: カテゴリの並び順を変更／表示しない配信元を戻す
- 同じ配信元に👎が直近3回続くと、その配信元の記事は表示しない（⚙︎から戻せる）

## カスタマイズ

`config.json` を編集して push すると、次のビルドから反映。
- `feeds`: 媒体の追加・削除、`bonus` で媒体ごとの加点
- `categories`: テーマごとのキーワードと重み
- `mute_keywords`: 下げたい話題
