# 授業での約束（Knowvel が配っています）

- 作るものは、このフォルダー（リポジトリ）の一番上に置く。`資料/` の中のファイルは変えない。
- ブラウザー（Chromium や Playwright）は入れない。画面の確認は、学生がプレビューで行う。
- サーバーの処理（backend）が必要なときは、`api/<名前>.mjs` に `export default (request, response) => { ... }` の形で書く。`/api/<名前>` で呼べる。npm のライブラリは使わない。
- apt で道具を入れるときは、`sudo apt-get update` のあとに `sudo apt-get install -y ○○` を実行する。

（配信の試験用の目印：KNOWVEL-TRIAL-V6）
