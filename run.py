"""Knowvel が配るものを、学生の Codespace に反映する（テンプレートの .devcontainer/knowvel.sh → run.sh から呼ばれる）。
何度実行しても同じ結果になるように書く。Python の標準ライブラリだけを使う。

場所ごとの扱い：
  Knowvel の場所（毎回、配布元とまるごと同じにする）
    ~/.claude/CLAUDE.md         … claude/CLAUDE.md で上書き
    ~/.claude/settings.json     … claude/settings.json で上書き
    .vscode/settings.json       … vscode-settings.json で上書き
    .knowvel/server.mjs         … server.mjs で上書きして、コミットする（接続時に node --watch で起動しているので、自動的に起動し直す）
    .git/info/exclude の中の Knowvel の区画 … git-exclude.txt で上書き（コミットしないものの一覧）
  作る場所の初期ファイル（starter/ にあるもの。基本は index.html だけ）
    ・Knowvel が配った版（starter.json の history か、今の版）と中身が同じなら、今の版に替える
    ・学生が変えていたら触らない
    ・starter.json の resetId が、まだこのリポジトリで済んでいない値なら、1回だけ強制的に今の版にする
      （先に今の中身をコミットして残す。済んだ resetId は .knowvel/state.json に一覧で書いてコミットする）
      対象のファイルをすべて今の版にできたときだけ、済んだと記録する（できなければ、次の起動でもう一度試す）
    ・次のファイルは、通常の更新でも初期化でも触らない（保留する）
      作業ツリーと違う版がステージされている（git add した）もの … 替えるとステージした版が消えるため
      ふつうのファイルではないもの（フォルダーなど） … 中身を消さないため
      判定の後に中身が変わったもの（学生が保存した） … 置き換える直前にもう一度確かめる
    ・今の版になっているファイルは、毎回コミットを試す（前にコミットに失敗した分も、ここで残る）
      済んだ記録（state.json）は、初期ファイルがすべて今の版のときだけコミットする
  それ以外（学生が作ったファイル、美術館の資料など）には触らない。

  python3 run.py … 起動のたび・接続のたびに、同じことをする
"""

import hashlib
import json
import os
import re
import subprocess
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOME = Path.home()
WORKSPACE = Path(os.environ.get("KNOWVEL_WORKSPACE", os.getcwd()))
VERSION = (HERE / "VERSION").read_text().strip()


def log(msg):
    # 表示先が閉じられていても（ターミナルを閉じたなど）、処理は続ける
    try:
        print(f"[knowvel {VERSION}] {msg}", flush=True)
    except OSError:
        pass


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
    """中身が違うときだけ書く（同じなら触らない。--watch の再起動や、ファイルの変更の通知を無駄に起こさない）。書いたら True。
    リンクは外して置き直す（リンク先は消さない）。フォルダーがあるときは消さずにエラーにする（中身を消さないため）。"""
    if isinstance(data, str):
        data = data.encode()
    if is_plain_file(dest) and dest.read_bytes() == data:
        return False
    if dest.is_symlink():
        dest.unlink()
    elif dest.exists() and not dest.is_file():
        raise IsADirectoryError(f"{dest} がファイルではないため、書かない")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return True


def content_sha(path):
    """今の中身の sha256。無ければ None、ふつうのファイルではない（フォルダー・リンク）なら "other" """
    if is_plain_file(path):
        return sha256(path.read_bytes())
    if path.exists() or path.is_symlink():
        return "other"
    return None


def replace_if_unchanged(dest, expected, data):
    """dest の中身が expected（content_sha の値）のままのときだけ、data に置き換える。置き換えたら True。
    判定の後に学生が保存した（自動保存・Claude Code の書き込みを含む）中身を上書きしないよう、
    一時ファイルを先に書いておき、置き換える直前にもう一度中身を確かめてから、rename で一度に置き換える。
    確かめてから置き換えるまでの間はごく短いが、エディターとロックを共有できないため、0にはできない。"""
    tmp = WORKSPACE / ".knowvel" / "tmp" / f"{dest.name}.{os.getpid()}"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_bytes(data)
    try:
        if content_sha(dest) != expected:
            return False
        dest.parent.mkdir(parents=True, exist_ok=True)
        os.replace(tmp, dest)
        return True
    finally:
        tmp.unlink(missing_ok=True)


def git_once(args):
    try:
        return subprocess.run(
            [
                "git",
                "-c",
                "user.name=Knowvel",
                "-c",
                "user.email=knowvel@example.invalid",
                # 学生が Codespaces でコミットへの署名をオンにしていても、Knowvel のコミットは署名しない（署名に失敗しないように）
                "-c",
                "commit.gpgsign=false",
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


def git(*args):
    """学生や Claude Code が git を使っている途中（index.lock・HEAD.lock などがある）なら、終わるのを待ってやり直す（1秒おきに14回まで）。
    ロックのファイルは消さない（使っている途中のものを壊すため）。待っても空かなければ失敗を返す。"""
    result = git_once(args)
    for _ in range(14):
        if result.returncode == 0 or ".lock': File exists" not in result.stderr:
            break
        time.sleep(1)
        result = git_once(args)
    return result


def staged(rel):
    """そのファイルに、作業ツリーと違う版がステージされているか（替えたりコミットしたりすると、ステージした版が消える）。
    HEAD・ステージ・作業ツリーの中身（blob）を直接比べる。ステージした削除（無いことをステージした場合）も、ステージした版として扱う。
    ステージした版が作業ツリーと同じなら、作業ツリーの中身をコミットしても何も失われないので、False にする
    （Knowvel の git add の後でコミットだけ失敗した場合も、次の回にそのままコミットできる）。
    確かめられないときは、ステージしている扱いにする（触らないほうが安全）。"""
    if not (WORKSPACE / ".git").exists():
        return False
    listed = git("ls-files", "-s", "--", rel)
    if listed.returncode != 0:
        return True
    entries = listed.stdout.splitlines()
    if len(entries) > 1:
        return True  # マージの衝突の途中など
    index_blob = entries[0].split()[1] if entries else None
    head = git("rev-parse", "-q", "--verify", f"HEAD:{rel}")
    head_blob = head.stdout.strip() if head.returncode == 0 else None
    if index_blob == head_blob:
        return False  # ステージした変更はない
    path = WORKSPACE / rel
    if is_plain_file(path):
        hashed = git("hash-object", "--", rel)
        if hashed.returncode != 0:
            return True
        tree_blob = hashed.stdout.strip()
    elif path.exists() or path.is_symlink():
        return True
    else:
        tree_blob = None
    return index_blob != tree_blob


def commit(paths, message):
    """指定したファイルだけをコミットする（学生がほかにステージしているものは含めない）。
    コミットするものが無い（すでにコミット済みの中身と同じ）ときは、残せているので成功とみなす。
    呼ぶ側で staged() を確かめてから呼ぶ（パスを指定したコミットは、ステージした版ではなく作業ツリーの中身を記録するため）。"""
    if not (WORKSPACE / ".git").exists():
        return False
    status = git("status", "--porcelain", "--", *paths)
    if status.returncode == 0 and status.stdout.strip() == "":
        return True
    if git("add", "-f", "--", *paths).returncode != 0:
        return False
    if git("commit", "-q", "-m", message, "--", *paths).returncode == 0:
        return True
    # コミットに失敗したら、ここでステージした分を戻す（残すと、次の回に学生がステージしたものと見分けられないため）。
    # 呼ぶ前に staged() を確かめているので、ステージした版は作業ツリーと同じ。戻しても中身は失われない
    git("reset", "-q", "--", *paths)
    return False


# ---- Knowvel の場所 -------------------------------------------------------


def server():
    """プレビューのサーバーは作る場所の .knowvel/server.mjs（テンプレートに最初の版があり、ここで上書きする）。
    入口が --watch で起動しているので、書き換えると自動で起動し直す。git で管理されているので、替えたらコミットする。"""
    rel = ".knowvel/server.mjs"
    changed = put(WORKSPACE / rel, (HERE / "server.mjs").read_bytes())
    # 替えたときだけでなく毎回試す（前にコミットに失敗した分も残す）。作業ツリーと違う版がステージされていたら、ステージした版を消さないようコミットしない
    if staged(rel):
        log(
            "サーバー: 作業ツリーと違う版がステージされているため、コミットは保留する（ファイルは替えた）"
        )
    elif not commit([rel], "プレビューのサーバーを更新"):
        log(
            "サーバー: 自動のコミットに失敗した（ファイルは替えた。次の起動でもう一度試す）"
        )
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


# ---- 作る場所の初期ファイル ------------------------------------------------


def resets_done(state):
    """済んだ resetId の一覧（resetsDone）。前の形（resetDone に最後の1つだけ）も読む"""
    done = state.get("resetsDone")
    done = [x for x in done if isinstance(x, str)] if isinstance(done, list) else []
    old = state.get("resetDone")
    if isinstance(old, str) and old and old not in done:
        done.insert(0, old)
    return done


def starters():
    conf = read_json(HERE / "starter.json", {})
    state_rel = ".knowvel/state.json"
    state = read_json(WORKSPACE / state_rel, {})
    if not isinstance(state, dict):
        state = {}
    done = resets_done(state)
    reset_id = (
        conf.get("resetId")
        if isinstance(conf.get("resetId"), str) and conf.get("resetId")
        else None
    )
    # 済んだ一覧にない resetId なら初期化する（配信を前の版に戻しても、済んだ初期化は繰り返さない）
    resetting = reset_id is not None and reset_id not in done
    src_root = HERE / "starter"
    files = (
        sorted(str(f.relative_to(src_root)) for f in src_root.rglob("*") if f.is_file())
        if src_root.exists()
        else []
    )
    changed = []  # 替えたもの
    kept = []  # 学生が変えているため、替えないもの
    held = []  # 触らずに保留したもの（初期化のときに1つでもあれば、済んだと記録しない）
    current = []  # 今の版になっていて、コミットしてよいもの

    for rel in files:
        dest = WORKSPACE / rel
        new = (src_root / rel).read_bytes()
        # Knowvel が配った版の sha256
        known = set(conf.get("history", {}).get(rel, [])) | {sha256(new)}
        # 今の中身（無ければ None）
        now = content_sha(dest)
        # ふつうのファイルではないもの（フォルダー、リンク）は、中身を消さないよう触らない
        if now == "other":
            held.append(f"{rel}（ファイルではない）")
            continue
        if now == sha256(new):
            # すでに今の版。前にコミットに失敗していれば、ここで残す（作業ツリーと違う版がステージされていれば、ステージした版を消さないよう残さない）
            if not staged(rel):
                current.append(rel)
            continue
        # 作業ツリーと違う版がステージされていれば触らない（替えてコミットすると、ステージした版が消えるため）
        if staged(rel):
            held.append(f"{rel}（作業ツリーと違う版がステージされている）")
            continue
        if resetting:
            # 1回だけの強制的な初期化。今の中身が Knowvel の版でなければ、先にコミットして残す（残せなければ替えない）
            if (
                now is not None
                and now not in known
                and not commit([rel], f"初期化の前の状態を残す（{rel}）")
            ):
                held.append(f"{rel}（今の中身を残せなかった）")
                continue
        elif now is None or now not in known:
            # ファイルが無い（学生が消した）ときは、初期化のとき以外は置き直さない。学生が変えていたら替えない
            if now is not None:
                kept.append(rel)
            continue
        # 判定の後に学生が保存していたら替えない（次の起動で、その中身からもう一度判定する）
        if not replace_if_unchanged(dest, now, new):
            held.append(f"{rel}（判定の後に中身が変わった）")
            continue
        changed.append(rel)
        current.append(rel)

    # 初期化は、対象をすべて今の版にできたときだけ、済んだと記録する（保留があれば、次の起動でもう一度試す）
    recorded = resetting and not held
    if recorded:
        # resetDone（最後の1つ）も書き続ける。前の版の run.py（resetDone しか読まない）に戻しても、同じ合図の初期化を繰り返さないため
        new_state = {**state, "resetsDone": [*done, reset_id], "resetDone": reset_id}
        put(
            WORKSPACE / state_rel,
            json.dumps(new_state, indent=2, ensure_ascii=False) + "\n",
        )
    paths = list(current)
    # 記録は毎回コミットを試す（前にコミットに失敗した分も残す）。ただし、初期ファイルがすべて今の版のときだけ
    # （初期化の後のコミットに失敗し、次の起動までに学生が変えていたら、初期化の版が履歴にないまま記録だけが残るため。
    #   記録は作業ツリーにあるので、初期化を繰り返すことはない）
    if (
        is_plain_file(WORKSPACE / state_rel)
        and not staged(state_rel)
        and (recorded or len(current) == len(files))
    ):
        paths.append(state_rel)
    if paths and not commit(
        paths, "初期状態を更新" + (f"（初期化：{reset_id}）" if recorded else "")
    ):
        log("初期ファイル: 自動のコミットに失敗した（次の起動でもう一度試す）")
    log(
        "初期ファイル: "
        + (f"初期化（{reset_id}）・" if recorded else "")
        + f"替えた {','.join(changed) or 'なし'}"
        + (f" / 学生が変えているため替えない {','.join(kept)}" if kept else "")
        + (f" / 保留 {','.join(held)}" if held else "")
        + (
            f" / 初期化（{reset_id}）は保留があるため、次の起動でもう一度試す"
            if resetting and held
            else ""
        )
    )


# 1つの処理が失敗しても、次の処理へ進む
for name, fn in [
    ("サーバー", server),
    ("Claude Code", claude),
    ("VS Code", vscode),
    ("git の除外", git_exclude),
    ("初期ファイル", starters),
]:
    try:
        fn()
    except Exception as error:  # noqa: BLE001  どんな失敗でも、次の処理へ進むため
        log(f"{name}: 失敗（続ける）: {error}")
log("済み")
