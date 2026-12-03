#!/usr/bin/env python3
"""決まった時間に動くエージェント（授業「AI実践 (1)」付録用）

  cron から決まった時間に呼び出されて、さくらのAI Engine の RAG に
  「今日の寮生活の注意」を聞き、答えをファイルに残します。
  人がコマンドを打たなくても、時間になれば自分で動くのがポイントです。

  使い方（手で1回動かす）:
    . ~/.ai_engine_env            # トークンを読み込む（EX2.1 で作るファイル）
    python3 daily_agent.py

  cron に登録すると、決まった時間に自動で動きます（手順書 EX2.4）。
  Python 3 の標準機能だけで動きます（インストール不要）。
"""
import datetime
import json
import os
import sys
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

API = os.environ.get("AI_ENGINE_URL", "https://api.ai.sakura.ad.jp/v1")
TAG = os.environ.get("DAILY_TAG", "seiki")   # 使う資料のタグ（正規版のしおり）
OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "daily")
WEEKDAYS = "月火水木金土日"

# 毎回の仕事（プロンプト）。ここを書き換えると、エージェントの仕事が変わる
TASK = (
    "今日は{date}（{wd}曜日）です。"
    "桜花寮の門限・点呼・消灯について、今日の寮生が気をつけることを3つ、"
    "それぞれ1行で短く教えてください。今日が休日の前日かどうかも考えてください。"
)


def ask_rag(query):
    token = os.environ.get("AI_ENGINE_TOKEN")
    if not token:
        sys.exit("AI_ENGINE_TOKEN が設定されていません。. ~/.ai_engine_env を先に実行してください。")
    body = {
        "model": "multilingual-e5-large",
        "chat_model": "gpt-oss-120b",
        "query": query,
        "tags": [TAG],
        "top_k": 3,
        "threshold": 0.6,
    }
    req = urllib.request.Request(
        API + "/documents/chat/",
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as res:
            return json.load(res)["answer"].strip()
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code}: {e.read().decode(errors='replace')[:300]}")
    except urllib.error.URLError as e:
        sys.exit(f"AI Engine につながりません: {e.reason}")


def main():
    now = datetime.datetime.now(ZoneInfo("Asia/Tokyo"))   # サーバーの時刻設定に関係なく日本時間で
    query = TASK.format(date=now.strftime("%Y年%m月%d日"), wd=WEEKDAYS[now.weekday()])
    answer = ask_rag(query)

    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, now.strftime("%Y-%m-%d_%H%M") + ".txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"[{now:%Y-%m-%d %H:%M}] {query}\n\n{answer}\n")
    print(f"[{now:%Y-%m-%d %H:%M}] 保存しました: {path}")


if __name__ == "__main__":
    main()
