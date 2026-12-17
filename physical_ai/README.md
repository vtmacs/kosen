# フィジカルAI 仮想ロボット（MCP + さくらのAI Engine）

さくらのAI Engine のAIが、MCP（AIに道具を使わせるための共通ルール）を通して、5×5マスの仮想ロボットを動かし、ゴール (4, 4) を目指すデモです。ロボットの動きは、ブラウザで見られます。

仕組みの解説ページ: [physical_ai.html](../physical_ai.html)

## ファイル

| ファイル | 役割 |
|---|---|
| `robot_client.py` | エージェントループ。AIに状況を送り、AIが選んだツールをMCPサーバーで実行して、結果をAIに返す |
| `robot_server.py` | ロボット本体（MCPサーバー）。ツール `get_sensors` / `move_robot` を提供し、状態を `robot_state.json` に書き出す |
| `web_view.py` | Flaskの画面。0.5秒ごとに `robot_state.json` を読み、ブラウザに表示する。開始ボタンと障害物の編集もここ |
| `state_store.py` | 3つのプロセスが `robot_state.json` を同時に読み書きしても壊れないようにする部品（ロックと、一時ファイル経由の書き込み） |
| `requirements.txt` | 必要なライブラリ（Flask / OpenAI SDK / MCP SDK） |

`robot_state.json`、`agent_log.json`、`robot_state.lock` は、動かすと作られます。`robot_client.py` は `robot_server.py` を自分で起動するので、ターミナルで起動するのは `web_view.py` と `robot_client.py` の2つだけです。

## 準備（Ubuntu 24.04）

Ubuntu 24.04 では、システムの Python に直接 `pip install` できません（`externally-managed-environment` エラーになります）。そこで、このフォルダの中に venv（このデモ専用のPython環境）を作ります。`sudo pip` や `--break-system-packages` は使いません。

### 1. venv を作るための部品を入れる（最初の1回だけ）

```bash
sudo apt update
sudo apt install -y python3-venv
```

### 2. ファイルを用意する

```bash
mkdir -p ~/physical_ai
cd ~/physical_ai
for f in robot_client.py robot_server.py web_view.py state_store.py requirements.txt; do curl -sfO https://vtmacs.github.io/kosen/physical_ai/$f; done
ls
```

リポジトリを `git clone` した場合は、`cd kosen/physical_ai` で、このフォルダに入るだけで構いません。

### 3. venv を作って、ライブラリを入れる（最初の1回だけ）

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

行の頭に `(.venv)` と出ていれば、venv の中にいます。

## 実行手順

ターミナルを **2つ** 使います。どちらのターミナルでも、このフォルダに入り、`source .venv/bin/activate` を実行してください（venv は、ターミナルごとに有効にする必要があります）。

### ターミナル1: 画面（web_view.py）

```bash
cd ~/physical_ai
source .venv/bin/activate
python web_view.py
```

ブラウザで http://127.0.0.1:5000 を開きます。

サーバーにSSHで入って動かしている場合は、自分のPCで次のようにSSHし直すと、自分のPCのブラウザで http://127.0.0.1:5000 を開けます。

```bash
ssh -L 5000:127.0.0.1:5000 <ユーザー名>@<サーバーのIPアドレス>
```

### ターミナル2: エージェント（robot_client.py）

```bash
cd ~/physical_ai
source .venv/bin/activate
read -rsp "AI_ENGINE_TOKEN: " AI_ENGINE_TOKEN; echo
export AI_ENGINE_TOKEN
python robot_client.py
```

`read -rsp` は、入力した文字を画面に出さず、コマンド履歴にも残しません。トークンを貼り付けて Enter を押してください。

画面のバッジが「robot_client.py 接続中」になったら、「▶ エージェント実行開始」を押します。止めるときは、それぞれのターミナルで Ctrl+C を押します。

### 環境変数

| 変数 | 必須 | 既定値（コードの値） |
|---|---|---|
| `AI_ENGINE_TOKEN` | 必須 | なし |
| `SAKURA_AI_BASE_URL` | 任意 | `https://api.ai.sakura.ad.jp/v1` |
| `SAKURA_AI_MODEL` | 任意 | `gpt-oss-120b` |

例: `export SAKURA_AI_MODEL=<使いたいモデル名>`（`python robot_client.py` の前に実行します）

AIを呼ぶたびに利用料がかかることがあります。料金や無料枠は変わることがあるので、さくらのAI Engine の公式ページで確認してください。

## よくあるエラー

| 表示・症状 | 原因と対処 |
|---|---|
| `error: externally-managed-environment` | venv の外で `pip install` しています。`source .venv/bin/activate` してから実行します |
| `The virtual environment was not created successfully because ensurepip is not available` | `python3-venv` が入っていません。準備1の `sudo apt install -y python3-venv` を実行し、`rm -rf .venv` してから作り直します |
| `ModuleNotFoundError: No module named 'flask'`（`'openai'`、`'mcp'` も同じ） | そのターミナルで venv が有効になっていません。`source .venv/bin/activate` を実行します |
| `エラー: 環境変数 AI_ENGINE_TOKEN が設定されていません。` | そのターミナルでトークンを入れていません。`read -rsp …` と `export AI_ENGINE_TOKEN` をやり直します（ターミナルを閉じると消えます） |
| `openai.AuthenticationError: Error code: 401` | トークンが間違っているか、無効です。コントロールパネルで確認し、入れ直します |
| `openai.NotFoundError` や `openai.BadRequestError`（モデル名やURLについてのメッセージ） | `SAKURA_AI_MODEL` か `SAKURA_AI_BASE_URL` が間違っています。`unset SAKURA_AI_MODEL SAKURA_AI_BASE_URL` で既定値に戻ります |
| `can't open file '…/robot_server.py'` が出て止まる | このフォルダの外で `robot_client.py` を起動しています。Ctrl+C で止め、`cd ~/physical_ai` してから起動します |
| `OSError: [Errno 98] Address already in use` | ポート5000を、前に起動した `web_view.py` などが使っています。そのターミナルで Ctrl+C を押すか、`ss -ltnp \| grep 5000` で確かめて止めます |
| 画面のバッジが「未接続」のまま | `robot_client.py` が起動していないか、別のフォルダで起動しています。2つのプログラムは、同じフォルダの `robot_state.json` でやり取りします |
| ブラウザで開けない（サーバーで動かしている場合） | 上の `ssh -L 5000:127.0.0.1:5000 …` でSSHし直します。`web_view.py` は 127.0.0.1 でだけ待ち受けるので、IPアドレスでは開けません |
| 「上限ステップ数 (20) に達したため終了しました。」 | AIが20回のやり取りでゴールまで行けませんでした。障害物を減らすか、もう一度実行します |
| 「バッテリー残量が10%以下のため移動を拒否しました」 | ロボット側の安全装置です。1マス進むたびに5%減り、1回の実行で18マス進むと止まります。次に「▶ エージェント実行開始」を押すと、100%から始まります |
