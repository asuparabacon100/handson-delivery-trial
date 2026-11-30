#!/usr/bin/env bash
# テンプレートの入口（.devcontainer/knowvel.sh）から呼ばれる。処理は run.py に書く。
# -I：学生の環境の Python の設定（PYTHONPATH やユーザーのパッケージ）に左右されないようにする
exec python3 -I "$(dirname "$0")/run.py" "$@"
