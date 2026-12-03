#!/usr/bin/env python3
"""決まった時間に動くエージェント（授業「AI実践 (1)」付録用）

  cron から決まった時間に呼び出されて、次の2段階で「今日の寮生活の注意」を作り、
  ファイルに残します。
    ① RAG でしおりを調べる（門限・点呼・消灯）
    ② 調べたことと今日の日付・曜日を AI に渡して、今日の注意にまとめる
  人がコマンドを打たなくても、時間になれば自分で動くのがポイントです。

  使い方（手で1回動かす）:
    . ~/.ai_engine_env            # トークンを読み込む（EX2.1 で作るファイル）
    python3 daily_agent.py

  cron に登録すると、決まった時間に自動で動きます（手順書 EX2.3）。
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

# ① しおりで調べること（RAG）。短く、しおりの書き方に近い言葉で聞くと見つかりやすい
SEARCH = "桜花寮の門限、点呼、消灯の時刻と、そのきまりを教えてください。"

# ② 毎回の仕事（プロンプト）。ここを書き換えると、エージェントの仕事が変わる
TASK = (
    "今日は{date}（{wd}曜日）です。"
    "下の【しおりで調べたこと】だけを根拠に、今日の寮生が気をつけることを3つ、"
    "それぞれ1行で短く書いてください。今日が休日の前日（金曜日・土曜日など）かどうかで、"
    "門限が変わることにも注意してください。\n\n【しおりで調べたこと】\n{facts}"
)


def post(path, body):
    token = os.environ.get("AI_ENGINE_TOKEN")
    if not token:
        sys.exit("AI_ENGINE_TOKEN が設定されていません。. ~/.ai_engine_env を先に実行してください。")
    req = urllib.request.Request(
        API + path,
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as res:
            return json.load(res)
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code}: {e.read().decode(errors='replace')[:300]}")
    except urllib.error.URLError as e:
        sys.exit(f"AI Engine につながりません: {e.reason}")


def search_shiori():
    """① RAG でしおりを調べる。答えと、見つかった資料のかけらを返す"""
    res = post("/documents/chat/", {
        "model": "multilingual-e5-large",
        "chat_model": "gpt-oss-120b",
        "query": SEARCH,
        "tags": [TAG],
        "top_k": 3,
        "threshold": 0.6,
    })
    sources = [s.get("content", "") for s in res.get("sources", [])]
    if not sources:
        sys.exit(f"しおりから情報が見つかりませんでした。タグ {TAG} の資料が登録されているか確かめてください（手順書 3.2）。")
    return res.get("answer", "").strip(), sources


def write_notice(now, answer, sources):
    """② 調べたことと今日の日付から、今日の注意をまとめる（チャット）"""
    facts = answer + "\n\n" + "\n---\n".join(sources)
    res = post("/chat/completions", {
        "model": "gpt-oss-120b",
        "messages": [{"role": "user", "content": TASK.format(
            date=now.strftime("%Y年%m月%d日"), wd=WEEKDAYS[now.weekday()], facts=facts)}],
        "max_tokens": 1000,
    })
    return res["choices"][0]["message"]["content"].strip()


def main():
    now = datetime.datetime.now(ZoneInfo("Asia/Tokyo"))   # サーバーの時刻設定に関係なく日本時間で
    answer, sources = search_shiori()          # ① しおりを調べる
    notice = write_notice(now, answer, sources)  # ② 今日の注意にまとめる

    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, now.strftime("%Y-%m-%d_%H%M") + ".txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"[{now:%Y-%m-%d %H:%M}] 今日（{WEEKDAYS[now.weekday()]}曜日）の寮生活の注意\n\n{notice}\n")
    print(f"[{now:%Y-%m-%d %H:%M}] 保存しました: {path}")


if __name__ == "__main__":
    main()
