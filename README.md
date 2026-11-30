# handson-delivery-trial

授業の Codespace に、Knowvel から設定・教材・サーバーを届けるための試験用リポジトリです。テンプレートの `.devcontainer/knowvel.sh` が、起動・接続のたびにこのリポジトリを `~/.knowvel/src` に git で取ってきて、`run.sh` を実行します。

| ファイル | 届け先・扱い |
| --- | --- |
| `run.sh` | 起動・接続のたびに実行する処理（`bash run.sh start` / `attach`。1行ずつ追うときは `bash -x run.sh start`） |
| `server.mjs` | 作る場所の `.knowvel/server.mjs`（プレビューのサーバー）。毎回上書きしてコミット |
| `claude/CLAUDE.md`・`claude/settings.json` | `~/.claude/` に毎回上書き |
| `vscode-settings.json` | `.vscode/settings.json` に毎回上書き |
| `git-exclude.txt` | `.git/info/exclude` の Knowvel の区画に毎回上書き（コミットしないもの） |
| `materials/` | `資料/` と毎回完全に一致させる |
| `starter/` | 作る場所の初期ファイル。Knowvel の版のままなら替える。`starter.json` の `resetId` で1回だけ強制的に初期化 |
| `starter.json` | `resetId`（初期化の合図）と、過去に配った初期ファイルの sha256（`history`） |
| `apt.txt` | 足りなければ apt で入れる |
| `VERSION` | 版の表示 |
