#!/usr/bin/env bash
# テンプレートの入口（.devcontainer/knowvel.sh）から、起動のたび・接続のたびに呼ばれる。
# 入口は start / attach を引数で渡してくるが、どちらも同じことをするので使わない。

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

# ---- それ以外（設定・サーバー・初期ファイル）は run.py で ----------------------
# -I：学生の環境の Python の設定（PYTHONPATH やユーザーのパッケージ）に左右されないようにする
exec python3 -I "$(dirname "$0")/run.py"
