#!/usr/bin/env bash
# テンプレートの入口（.devcontainer/knowvel.sh）から、起動のたび・接続のたびに呼ばれる。処理は run.py に書く。
# 入口は start / attach を引数で渡してくるが、どちらも同じことをするので使わない。
# -I：学生の環境の Python の設定（PYTHONPATH やユーザーのパッケージ）に左右されないようにする
exec python3 -I "$(dirname "$0")/run.py"
