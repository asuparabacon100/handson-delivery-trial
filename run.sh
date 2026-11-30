#!/usr/bin/env bash
# Knowvel が配るものを、学生の Codespace に反映する（テンプレートの .devcontainer/knowvel.sh から呼ばれる）。
# 何度実行しても同じ結果になるように書く。
#
# 場所ごとの扱い：
#   Knowvel の場所（毎回、配布元とまるごと同じにする）
#     資料/                      … materials/ と完全に一致させる（無いファイルは消す）
#     ~/.claude/CLAUDE.md         … claude/CLAUDE.md で上書き
#     ~/.claude/settings.json     … claude/settings.json で上書き
#     .vscode/settings.json       … vscode-settings.json で上書き
#     .knowvel/server.mjs         … server.mjs で上書きして、コミットする（接続時に node --watch で起動しているので、自動的に起動し直す）
#     .git/info/exclude の中の Knowvel の区画 … git-exclude.txt で上書き（コミットしないものの一覧）
#   作る場所の初期ファイル（starter/ にあるもの。基本は index.html だけ）
#     ・Knowvel が配った版（starter.json の history か、今の版）と中身が同じなら、今の版に替える
#     ・学生が変えていたら触らない
#     ・starter.json の resetId が、まだこのリポジトリで済んでいない値なら、1回だけ強制的に今の版にする
#       （先に今の中身をコミットして残す。済んだことは .knowvel/state.json に書いてコミットする）
#     ・替えたら、そのファイルだけを自動でコミットする
#   それ以外（学生が作ったファイル、美術館の資料など）には触らない。
#
#   bash run.sh start / attach … 起動のたび・接続のたび（同じことをする）
#   1行ずつ追いたいときは bash -x run.sh start
#
# set -e は使わない（ある処理が失敗しても、次の処理へ進む）。失敗は各処理の中で note に書く。

HERE="$(cd "$(dirname "$0")" && pwd)"
W="${KNOWVEL_WORKSPACE:-$PWD}"
KH="${KNOWVEL_HOME:-$HOME/.knowvel}"
PHASE="${1:-start}"
VERSION="$(cat "$HERE/VERSION" 2>/dev/null)"
REPORT=()

log() { echo "[knowvel $VERSION] $*"; }
note() { REPORT+=("$*"); log "$*"; }

# put 元 先：中身が違うときだけ写す（同じなら触らない。--watch の再起動や、ファイルの変更の通知を無駄に起こさない）
# 写したら 0、同じだった・写せなかったら 1
put() {
  local src="$1" dest="$2"
  if [ -f "$dest" ] && [ ! -L "$dest" ] && cmp -s "$src" "$dest"; then return 1; fi
  if [ -L "$dest" ] || { [ -e "$dest" ] && [ ! -f "$dest" ]; }; then rm -rf "$dest"; fi
  mkdir -p "$(dirname "$dest")" && cp "$src" "$dest" && return 0
  note "書けなかった: $dest"
  return 1
}
# put_text 先 < 中身
put_text() {
  local tmp r
  tmp="$(mktemp)"
  cat >"$tmp"
  put "$tmp" "$1"
  r=$?
  rm -f "$tmp"
  return $r
}

g() { timeout 20 git -C "$W" -c user.name=Knowvel -c user.email=knowvel@example.invalid "$@"; }

# commit メッセージ パス…：指定したファイルだけをコミットする（学生がほかにステージしているものは含めない）。
# コミットするものが無い（すでにコミット済みの中身と同じ）ときは、残せているので成功とみなす。
commit() {
  local msg="$1" st
  shift
  [ -d "$W/.git" ] || return 1
  st="$(g status --porcelain -- "$@")" || return 1
  [ -z "$st" ] && return 0
  g add -f -- "$@" && g commit -q -m "$msg" -- "$@"
}

# 末尾の空行を落として出す
trim_end() { awk '{ b[++n] = $0 } END { while (n > 0 && b[n] == "") n--; for (i = 1; i <= n; i++) print b[i] }'; }

# ---- Knowvel の場所 -------------------------------------------------------

# プレビューのサーバーは作る場所の .knowvel/server.mjs（テンプレートに最初の版があり、ここで上書きする）。
# 入口が --watch で起動しているので、書き換えると自動で起動し直す。git で管理されているので、替えたらコミットする。
server() {
  local rel=".knowvel/server.mjs"
  if put "$HERE/server.mjs" "$W/$rel"; then
    commit "プレビューのサーバーを更新" "$rel" || note "サーバー: 自動のコミットに失敗した（ファイルは替えた）"
    log "サーバー: 更新した"
  else
    log "サーバー: 変更なし"
  fi
}

claude() {
  local c=""
  put "$HERE/claude/CLAUDE.md" "$HOME/.claude/CLAUDE.md" && c=1
  put "$HERE/claude/settings.json" "$HOME/.claude/settings.json" && c=1
  if [ -n "$c" ]; then log "Claude Code の設定: 更新した"; else log "Claude Code の設定: 変更なし"; fi
}

vscode() {
  if put "$HERE/vscode-settings.json" "$W/.vscode/settings.json"; then log "VS Code の設定: 更新した"; else log "VS Code の設定: 変更なし"; fi
}

# .git/info/exclude（このリポジトリの中だけで効く、コミットしないものの一覧）の Knowvel の区画を書き直す
git_exclude() {
  [ -d "$W/.git" ] || return
  local file="$W/.git/info/exclude"
  local start="# knowvel:start（この区画は Knowvel が毎回書き直す）" end="# knowvel:end"
  {
    if [ -f "$file" ]; then
      # Knowvel の区画を除いた残り
      awk -v s="$start" -v e="$end" '$0 == s { skip = 1; next } skip { if ($0 == e) skip = 0; next } { print }' "$file" | trim_end
    fi
    echo "$start"
    trim_end <"$HERE/git-exclude.txt"
    echo "$end"
  } | put_text "$file"
}

# 資料/ を materials/ と完全に一致させる（-c：中身で比べ、同じファイルは書かない）
materials() {
  [ -d "$HERE/materials" ] || return
  local dest="$W/資料" out
  if [ -L "$dest" ] || { [ -e "$dest" ] && [ ! -d "$dest" ]; }; then rm -rf "$dest"; fi
  if ! out="$(rsync -rc --delete --itemize-changes "$HERE/materials/" "$dest/")"; then
    note "資料: 失敗した"
    return
  fi
  note "資料: 書いた $(grep -c '^>f' <<<"$out")・消した $(grep -c '^\*deleting' <<<"$out")"
}

apt_tools() {
  local p missing=()
  for p in $(cat "$HERE/apt.txt" 2>/dev/null); do
    [ "$(dpkg-query -W -f='${Status}' "$p" 2>/dev/null)" = "install ok installed" ] || missing+=("$p")
  done
  if [ ${#missing[@]} -eq 0 ]; then
    log "道具: 変更なし"
    return
  fi
  mkdir -p "$KH"
  # setsid -f：この処理が終わっても後ろで続ける。flock -n：ほかで入れている途中なら何もしない
  setsid -f flock -n "$KH/apt.lock" bash -c \
    'sudo apt-get update -qq && sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends "$@" && echo "[knowvel] apt 完了: $*"' \
    _ "${missing[@]}" </dev/null >>"$KH/apt.log" 2>&1
  note "道具: 後ろで入れ始めた（${missing[*]}）"
}

# ---- 作る場所の初期ファイル ------------------------------------------------

starters() {
  [ -d "$HERE/starter" ] || return
  local conf="$HERE/starter.json" state_rel=".knowvel/state.json"
  local reset_id done_id resetting="" rel src dest now known
  local changed=() kept=()
  reset_id="$(jq -r '.resetId | strings' "$conf" 2>/dev/null)"
  done_id="$(jq -r '.resetDone | strings' "$W/$state_rel" 2>/dev/null)"
  if [ -n "$reset_id" ] && [ "$reset_id" != "$done_id" ]; then resetting=1; fi

  while IFS= read -r -d '' rel; do
    rel="${rel#./}"
    src="$HERE/starter/$rel"
    dest="$W/$rel"
    now=""
    if [ -f "$dest" ] && [ ! -L "$dest" ]; then
      cmp -s "$src" "$dest" && continue # すでに今の版
      now="$(sha256sum <"$dest" | cut -d' ' -f1)"
    fi
    known="$(jq -r --arg f "$rel" '.history[$f][]?' "$conf" 2>/dev/null)" # Knowvel が過去に配った版の sha256

    if [ -n "$resetting" ]; then
      # 1回だけの強制的な初期化。今の中身が Knowvel の版でなければ、先にコミットして残す（残せなければ替えない）
      if [ -n "$now" ] && ! grep -qxF "$now" <<<"$known" && ! commit "初期化の前の状態を残す（$rel）" "$rel"; then
        note "初期ファイル: $rel の今の中身を残せなかったため、初期化しない"
        continue
      fi
    elif [ -z "$now" ]; then
      continue # ファイルが無い（学生が消した）ときは、初期化のとき以外は置き直さない
    elif ! grep -qxF "$now" <<<"$known"; then
      kept+=("$rel") # 学生が変えている
      continue
    fi
    put "$src" "$dest" && changed+=("$rel")
  done < <(cd "$HERE/starter" && find . -type f -print0)

  local paths=("${changed[@]}")
  if [ -n "$resetting" ]; then
    jq -n --arg id "$reset_id" '{resetDone: $id}' | put_text "$W/$state_rel"
    paths+=("$state_rel")
  fi
  if [ ${#paths[@]} -gt 0 ]; then
    commit "初期状態を更新${resetting:+（初期化：$reset_id）}" "${paths[@]}" || note "初期ファイル: 自動のコミットに失敗した（ファイルは替えた）"
  fi
  local IFS=, # 一覧は , でつなぐ
  note "初期ファイル: ${resetting:+初期化（$reset_id）・}替えた ${changed[*]:-なし}${kept[*]:+ / 学生が変えているため替えない ${kept[*]}}"
}

# ---- START.md（試験用の確認結果つき。本番では版だけにする） -----------------

oneline() { awk 'NR > 1 { printf " | " } { printf "%s", $0 }'; }

diagnostics() {
  local c tools=""
  for c in pdftoppm rg pip sqlite3; do
    if command -v "$c" >/dev/null; then tools+="$c=あり "; else tools+="$c=なし "; fi
  done
  REPORT+=("道具: $tools")
  local st
  st="$(g status --short | oneline)"
  REPORT+=("git status: ${st:-変更なし}")
  REPORT+=("git log（最近3件）: $(g log --format='%an: %s' -3 | oneline)")
  REPORT+=("サーバーのプロセス: $(pgrep -f '[.]knowvel/server.mjs' | wc -l)")
  REPORT+=("プレビュー（localhost:3000）: $(curl -s -o /dev/null -w '%{http_code}' localhost:3000/)")
  REPORT+=("Claude の設定の env: $(jq -c .env "$HOME/.claude/settings.json" 2>/dev/null)")
}

start_page() {
  local file="$W/START.md" body r
  [ -f "$file" ] || return
  # 前に書いた「配信の版」の区画を除く
  body="$(awk '{ b[++n] = $0 } END { m = n; for (i = 1; i < n; i++) if (b[i] == "---" && index(b[i + 1], "配信の版：") == 1) { m = i - 1; break } for (i = 1; i <= m; i++) print b[i] }' "$file" | trim_end)"
  {
    printf '%s\n\n---\n配信の版：%s（%s・%s）\n\n' "$body" "$VERSION" "$PHASE" "$(date -u +%FT%TZ)"
    for r in "${REPORT[@]}"; do printf -- '- %s\n' "$r"; done
  } >"$file"
}

server
claude
vscode
git_exclude
materials
apt_tools
starters
diagnostics
start_page
log "$PHASE: 済み"
