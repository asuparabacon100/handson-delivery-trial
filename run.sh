#!/usr/bin/env bash
# テンプレートの入口（.devcontainer/knowvel.sh）から、起動のたび・接続のたびに呼ばれる。
# 入口は start / attach を引数で渡してくるが、どちらも同じことをするので使わない。

HERE="$(cd "$(dirname "$0")" && pwd)"
WORKSPACE="${KNOWVEL_WORKSPACE:-$PWD}"
KNOWVEL_HOME="${KNOWVEL_HOME:-$HOME/.knowvel}"

# ---- 足す道具（apt） -------------------------------------------------------
# 入っていないものだけを、後ろで入れる（入れ終わるのを待たない。1分ほどかかることがある）。
# flock -n：ほかで入れている途中なら何もしない。結果は ~/.knowvel/apt.log に残る。
APT_PACKAGES="sqlite3"

missing=""
for p in $APT_PACKAGES; do
  [ "$(dpkg-query -W -f='${Status}' "$p" 2>/dev/null)" = "install ok installed" ] || missing="$missing $p"
done
if [ -n "$missing" ]; then
  mkdir -p "$KNOWVEL_HOME"
  setsid -f flock -n "$KNOWVEL_HOME/apt.lock" bash -c \
    "sudo apt-get update -qq && sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends $missing && echo '[knowvel] apt 完了:$missing'" \
    </dev/null >>"$KNOWVEL_HOME/apt.log" 2>&1
  echo "[knowvel] 道具: 後ろで入れ始めた（${missing# }）"
fi

# ---- 設定・サーバー・初期ファイル（run.py） -----------------------------------
# -I：学生の環境の Python の設定（PYTHONPATH やユーザーのパッケージ）に左右されないようにする
python3 -I "$HERE/run.py"

# ---- 試験用：確認の結果を START.md の最後に書く（本番では消す） ----------------
cd "$WORKSPACE" || exit 0
[ -f START.md ] || exit 0
mark='<!-- knowvel:確認（この下は Knowvel が毎回書き直す） -->'
sed -i "/^$mark\$/,\$d" START.md # 前に書いた分を消す

tools=""
for c in pdftoppm rg pip sqlite3; do
  if command -v "$c" >/dev/null; then tools="$tools $c=あり"; else tools="$tools $c=なし"; fi
done
status="$(git status --short | tr '\n' ' ')"

{
  echo "$mark"
  echo "---"
  echo "配信の版：$(cat "$HERE/VERSION")（$(date -u +%FT%TZ)）"
  echo
  echo "- 道具:$tools"
  echo "- git status: ${status:-変更なし}"
  echo "- git log（最近3件）: $(git log --format='%an: %s' -3 | paste -sd/ -)"
  echo "- サーバーのプロセス: $(pgrep -f '[.]knowvel/server.mjs' | wc -l)"
  echo "- プレビュー（localhost:3000）: $(curl -s -o /dev/null -w '%{http_code}' localhost:3000/)"
  echo "- Claude の設定の env: $(jq -c .env ~/.claude/settings.json 2>/dev/null)"
} >>START.md
