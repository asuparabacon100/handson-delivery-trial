"""Knowvel が配るものを、学生の Codespace に反映する（テンプレートの .devcontainer/knowvel.sh → run.sh から呼ばれる）。
何度実行しても同じ結果になるように書く。Python の標準ライブラリだけを使う。

場所ごとの扱い：
  Knowvel の場所（毎回、配布元とまるごと同じにする）
    資料/                      … materials/ と完全に一致させる（無いファイルは消す）
    ~/.claude/CLAUDE.md         … claude/CLAUDE.md で上書き
    ~/.claude/settings.json     … claude/settings.json で上書き
    .vscode/settings.json       … vscode-settings.json で上書き
    .knowvel/server.mjs         … server.mjs で上書きして、コミットする（接続時に node --watch で起動しているので、自動的に起動し直す）
    .git/info/exclude の中の Knowvel の区画 … git-exclude.txt で上書き（コミットしないものの一覧）
  作る場所の初期ファイル（starter/ にあるもの。基本は index.html だけ）
    ・Knowvel が配った版（starter.json の history か、今の版）と中身が同じなら、今の版に替える
    ・学生が変えていたら触らない
    ・starter.json の resetId が、まだこのリポジトリで済んでいない値なら、1回だけ強制的に今の版にする
      （先に今の中身をコミットして残す。済んだことは .knowvel/state.json に書いてコミットする）
    ・替えたら、そのファイルだけを自動でコミットする
  それ以外（学生が作ったファイル、美術館の資料など）には触らない。

  python3 run.py … 起動のたび・接続のたびに、同じことをする
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOME = Path.home()
WORKSPACE = Path(os.environ.get("KNOWVEL_WORKSPACE", os.getcwd()))
KNOWVEL_HOME = Path(os.environ.get("KNOWVEL_HOME", HOME / ".knowvel"))
VERSION = (HERE / "VERSION").read_text().strip()
report = []


def log(msg):
    # 表示先が閉じられていても（ターミナルを閉じたなど）、処理は続ける
    try:
        print(f"[knowvel {VERSION}] {msg}", flush=True)
    except OSError:
        pass


def note(msg):
    report.append(msg)
    log(msg)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read_json(path, fallback):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return fallback


def is_plain_file(path):
    """ふつうのファイル（シンボリックリンクではない）か"""
    return path.is_file() and not path.is_symlink()


def put(dest, data):
    """中身が違うときだけ書く（同じなら触らない。--watch の再起動や、ファイルの変更の通知を無駄に起こさない）。書いたら True"""
    if isinstance(data, str):
        data = data.encode()
    if is_plain_file(dest) and dest.read_bytes() == data:
        return False
    if dest.is_symlink() or dest.is_file():
        dest.unlink()
    elif dest.exists():
        shutil.rmtree(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return True


def git(*args):
    try:
        return subprocess.run(
            [
                "git",
                "-c",
                "user.name=Knowvel",
                "-c",
                "user.email=knowvel@example.invalid",
                *args,
            ],
            check=False,
            cwd=WORKSPACE,
            capture_output=True,
            text=True,
            timeout=20,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return subprocess.CompletedProcess(args, 1, "", str(error))


def commit(paths, message):
    """指定したファイルだけをコミットする（学生がほかにステージしているものは含めない）。
    コミットするものが無い（すでにコミット済みの中身と同じ）ときは、残せているので成功とみなす。"""
    if not (WORKSPACE / ".git").exists():
        return False
    status = git("status", "--porcelain", "--", *paths)
    if status.returncode == 0 and status.stdout.strip() == "":
        return True
    if git("add", "-f", "--", *paths).returncode != 0:
        return False
    return git("commit", "-q", "-m", message, "--", *paths).returncode == 0


# ---- Knowvel の場所 -------------------------------------------------------


def server():
    """プレビューのサーバーは作る場所の .knowvel/server.mjs（テンプレートに最初の版があり、ここで上書きする）。
    入口が --watch で起動しているので、書き換えると自動で起動し直す。git で管理されているので、替えたらコミットする。"""
    rel = ".knowvel/server.mjs"
    changed = put(WORKSPACE / rel, (HERE / "server.mjs").read_bytes())
    if changed and not commit([rel], "プレビューのサーバーを更新"):
        note("サーバー: 自動のコミットに失敗した（ファイルは替えた）")
    log(f"サーバー: {'更新した' if changed else '変更なし'}")


def claude():
    a = put(
        HOME / ".claude" / "CLAUDE.md", (HERE / "claude" / "CLAUDE.md").read_bytes()
    )
    b = put(
        HOME / ".claude" / "settings.json",
        (HERE / "claude" / "settings.json").read_bytes(),
    )
    log(f"Claude Code の設定: {'更新した' if a or b else '変更なし'}")


def vscode():
    changed = put(
        WORKSPACE / ".vscode" / "settings.json",
        (HERE / "vscode-settings.json").read_bytes(),
    )
    log(f"VS Code の設定: {'更新した' if changed else '変更なし'}")


def git_exclude():
    """.git/info/exclude（このリポジトリの中だけで効く、コミットしないものの一覧）の Knowvel の区画を書き直す"""
    if not (WORKSPACE / ".git").exists():
        return
    file = WORKSPACE / ".git" / "info" / "exclude"
    start = "# knowvel:start（この区画は Knowvel が毎回書き直す）"
    end = "# knowvel:end"
    ours = (HERE / "git-exclude.txt").read_text().strip()
    text = file.read_text() if file.exists() else ""
    # 前に書いた区画を除いた残り
    kept = re.sub(
        r"\n?" + re.escape(start) + r"[\s\S]*?" + re.escape(end) + r"\n?",
        "\n",
        text,
        count=1,
    ).rstrip("\n")
    put(file, (kept + "\n" if kept else "") + f"{start}\n{ours}\n{end}\n")


def materials():
    """資料/ を materials/ と完全に一致させる"""
    counts = {"written": 0, "removed": 0}

    def sync(src, dest):
        if dest.is_symlink() or (dest.exists() and not dest.is_dir()):
            dest.unlink()
        dest.mkdir(parents=True, exist_ok=True)
        want = {entry.name: entry for entry in src.iterdir()}
        for entry in dest.iterdir():
            if entry.name not in want:
                if entry.is_dir() and not entry.is_symlink():
                    shutil.rmtree(entry)
                else:
                    entry.unlink()
                counts["removed"] += 1
        for name, entry in want.items():
            if entry.is_dir():
                sync(entry, dest / name)
            elif put(dest / name, entry.read_bytes()):
                counts["written"] += 1

    if (HERE / "materials").exists():
        sync(HERE / "materials", WORKSPACE / "資料")
    note(f"資料: 書いた {counts['written']}・消した {counts['removed']}")


def apt():
    wanted = (HERE / "apt.txt").read_text().split()
    missing = [
        p
        for p in wanted
        if subprocess.run(
            ["dpkg-query", "-W", "-f=${Status}", p],
            check=False,
            capture_output=True,
            text=True,
        ).stdout
        != "install ok installed"
    ]
    if not missing:
        return log("道具: 変更なし")
    KNOWVEL_HOME.mkdir(parents=True, exist_ok=True)
    names = " ".join(missing)
    script = (
        "sudo apt-get update -qq && sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends "
        f'{names} && echo "[knowvel] apt 完了: {names}"'
    )
    with open(KNOWVEL_HOME / "apt.log", "a") as out:
        # 後ろで続ける（この処理が終わっても止めない）。flock -n：ほかで入れている途中なら何もしない
        subprocess.Popen(
            ["flock", "-n", str(KNOWVEL_HOME / "apt.lock"), "bash", "-c", script],
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=out,
            start_new_session=True,
        )
    note(f"道具: 後ろで入れ始めた（{names}）")


# ---- 作る場所の初期ファイル ------------------------------------------------


def starters():
    conf = read_json(HERE / "starter.json", {})
    state_rel = ".knowvel/state.json"
    state = read_json(WORKSPACE / state_rel, {})
    reset_id = (
        conf.get("resetId")
        if isinstance(conf.get("resetId"), str) and conf.get("resetId")
        else None
    )
    resetting = reset_id is not None and state.get("resetDone") != reset_id
    src_root = HERE / "starter"
    files = (
        sorted(str(f.relative_to(src_root)) for f in src_root.rglob("*") if f.is_file())
        if src_root.exists()
        else []
    )
    changed = []
    kept = []

    for rel in files:
        dest = WORKSPACE / rel
        new = (src_root / rel).read_bytes()
        known = set(conf.get("history", {}).get(rel, [])) | {
            sha256(new)
        }  # Knowvel が配った版の sha256
        now = (
            sha256(dest.read_bytes()) if is_plain_file(dest) else None
        )  # 今の中身（無ければ None）
        if now == sha256(new):
            continue  # すでに今の版
        if resetting:
            # 1回だけの強制的な初期化。今の中身が Knowvel の版でなければ、先にコミットして残す（残せなければ替えない）
            if (
                now is not None
                and now not in known
                and not commit([rel], f"初期化の前の状態を残す（{rel}）")
            ):
                note(f"初期ファイル: {rel} の今の中身を残せなかったため、初期化しない")
                continue
            put(dest, new)
            changed.append(rel)
        elif now is None:
            pass  # ファイルが無い（学生が消した）ときは、初期化のとき以外は置き直さない
        elif now in known:
            put(dest, new)
            changed.append(rel)
        else:
            kept.append(rel)  # 学生が変えている

    paths = list(changed)
    if resetting:
        put(
            WORKSPACE / state_rel,
            json.dumps({**state, "resetDone": reset_id}, indent=2, ensure_ascii=False)
            + "\n",
        )
        paths.append(state_rel)
    if paths and not commit(
        paths, "初期状態を更新" + (f"（初期化：{reset_id}）" if resetting else "")
    ):
        note("初期ファイル: 自動のコミットに失敗した（ファイルは替えた）")
    note(
        "初期ファイル: "
        + (f"初期化（{reset_id}）・" if resetting else "")
        + f"替えた {','.join(changed) or 'なし'}"
        + (f" / 学生が変えているため替えない {','.join(kept)}" if kept else "")
    )


# ---- START.md（試験用の確認結果つき。本番では版だけにする） -----------------


def diagnostics():
    def sh(cmd):
        out = subprocess.run(
            ["bash", "-c", cmd],
            check=False,
            cwd=WORKSPACE,
            capture_output=True,
            text=True,
        ).stdout
        return out.strip().replace("\n", " | ")

    checks = [
        (
            "道具",
            'for c in pdftoppm rg pip sqlite3; do command -v $c >/dev/null && printf "$c=あり " || printf "$c=なし "; done',
        ),
        ("git status", "git status --short"),
        ("git log（最近3件）", 'git log --format="%an: %s" -3'),
        ("サーバーのプロセス", 'pgrep -f "[.]knowvel/server.mjs" | wc -l'),
        (
            "プレビュー（localhost:3000）",
            "curl -s -o /dev/null -w '%{http_code}' localhost:3000/",
        ),
    ]
    for label, cmd in checks:
        report.append(f"{label}: {sh(cmd) or '変更なし'}")
    env = read_json(HOME / ".claude" / "settings.json", {}).get("env")
    report.append(
        f"Claude の設定の env: {json.dumps(env, ensure_ascii=False, separators=(',', ':'))}"
    )


def start_page():
    file = WORKSPACE / "START.md"
    if not file.exists():
        return
    text = re.sub(
        r"\n---\n配信の版：[\s\S]*$", "\n", file.read_text()
    )  # 前に書いた区画を除く
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    block = (
        f"\n---\n配信の版：{VERSION}（{now}）\n\n"
        + "\n".join(f"- {r}" for r in report)
        + "\n"
    )
    file.write_text(text.rstrip("\n") + "\n" + block)


# 1つの処理が失敗しても、次の処理へ進む
for name, fn in [
    ("サーバー", server),
    ("Claude Code", claude),
    ("VS Code", vscode),
    ("git の除外", git_exclude),
    ("資料", materials),
    ("道具", apt),
    ("初期ファイル", starters),
    ("確認", diagnostics),
    ("START.md", start_page),
]:
    try:
        fn()
    except Exception as error:  # noqa: BLE001  どんな失敗でも、次の処理へ進むため
        note(f"{name}: 失敗（続ける）: {error}")
log("済み")
