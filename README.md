# handson-delivery-trial

授業の Codespace に、Knowvel から設定・教材・サーバーを届けるための試験用リポジトリです。テンプレートの `.devcontainer/knowvel.sh` が、起動・接続のたびにこのリポジトリを `~/.knowvel/src` に git で取ってきて、`run.sh` を実行します。`run.sh` は `run.py` を呼ぶだけです。

| ファイル | 届け先・扱い |
| --- | --- |
| `run.sh` | 入口から呼ばれる。`run.py` を呼ぶだけ（入口はこのファイル名で固定。中で呼ぶものは後から変えられる） |
| `run.py` | 起動・接続のたびに実行する処理（`python3 run.py`。起動・接続のどちらも同じことをする）。標準ライブラリだけを使う |
| `server.mjs` | 作る場所の `.knowvel/server.mjs`（プレビューのサーバー）。毎回上書きしてコミット |
| `claude/CLAUDE.md`・`claude/settings.json` | `~/.claude/` に毎回上書き |
| `vscode-settings.json` | `.vscode/settings.json` に毎回上書き |
| `git-exclude.txt` | `.git/info/exclude` の Knowvel の区画に毎回上書き（コミットしないもの） |
| `materials/` | `資料/` と毎回完全に一致させる |
| `starter/` | 作る場所の初期ファイル。Knowvel の版のままなら替える。`starter.json` の `resetId` で1回だけ強制的に初期化 |
| `starter.json` | `resetId`（初期化の合図）と、過去に配った初期ファイルの sha256（`history`） |
| `apt.txt` | 足りなければ apt で入れる |
| `VERSION` | 版の表示 |
