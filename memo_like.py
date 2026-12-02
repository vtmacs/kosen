#!/usr/bin/env python3
"""MeMo（Memory as a Model）の「Executive」の動きをまねるスクリプト

  本物の MeMo では、資料の知識を小さなモデル（Memory）に学習させます。
  この授業では学習の代わりに、さくらのAI Engine の RAG を Memory 役にします。

  Executive（gpt-oss-120b）が、質問を小さな質問に分けて Memory に何度も聞き、
  集めた答えをまとめて回答します。

  使い方:
    export AI_ENGINE_TOKEN="<発行したアカウントトークン>"
    python3 memo_like.py "質問"

  Python 3 の標準機能だけで動きます（インストール不要）。
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request

API = os.environ.get("AI_ENGINE_URL", "https://api.ai.sakura.ad.jp/v1")
TAG = os.environ.get("MEMO_TAG", "seiki")      # Memory 役に使う資料のタグ
TOP_K = int(os.environ.get("MEMO_TOP_K", "3"))  # Memory が1回に見る資料のかけらの数（4.1 と同じ3）
MAX_ASK = int(os.environ.get("MEMO_MAX_ASK", "8"))  # Memory に聞く回数の上限

DEFAULT_QUESTION = "点呼に遅れた寮生が翌朝いっしょに散歩する相手は、何年に、何に選ばれましたか？"

EXECUTIVE_RULES = """あなたは Executive です。質問に答えるために、Memory に小さな質問を1つずつ送ります。
Memory は「さくら高専 学生寮のしおり」の内容だけを知っていて、1回に1つの事実しか答えられません。

次のどちらか1つだけを、JSON で返してください。説明やコードブロックは付けないでください。
- まだ情報が足りないとき: {"ask": "Memory への小さな質問"}
- 答えられるとき:       {"final": "質問への最終的な答え"}

きまり:
- 最初は、元の質問をそのまま聞かない。まず手がかりになる1つの事実（だれ・どこ・なに）を聞く
- 1回に聞くのは1つの事実だけにする
- 前の答えで分かったこと（名前など）を、次の質問に入れる
- 同じ質問をくり返さない
- Memory が「不明」と答えたら、あきらめずに言葉を変えて聞き直す。分かっている名前そのものについて広く聞く（例：「○○について教えてください」）のもよい
- 最終的な答えは、Memory から聞いたことだけを根拠にする"""


def post(path, body):
    token = os.environ.get("AI_ENGINE_TOKEN")
    if not token:
        sys.exit("AI_ENGINE_TOKEN が設定されていません。先に export してください。")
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


def executive(messages):
    """Executive（チャットモデル）に、次にすることを決めてもらう"""
    res = post("/chat/completions", {
        "model": "gpt-oss-120b",
        "messages": messages,
        "temperature": 0.2,
    })
    return res["choices"][0]["message"]["content"].strip()


def memory(question):
    """Memory 役（RAG）に、小さな質問を1つ聞く。答えと、見た資料のかけらを返す"""
    res = post("/documents/chat/", {
        "model": "multilingual-e5-large",
        "chat_model": "gpt-oss-120b",
        "query": question,
        "tags": [TAG],
        "top_k": TOP_K,
        "threshold": 0.6,
    })
    seen = [s.get("content", "") for s in res.get("sources", [])]
    return res["answer"].strip(), seen


def short(text, n=40):
    """見た資料のかけらを、1行の短い文にする"""
    text = " ".join(text.split())
    return text[:n] + ("…" if len(text) > n else "")


def read_json(text):
    """Executive の返事から JSON を取り出す（前後に余計な文字があっても読む）"""
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return {}
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return {}


def main():
    question = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_QUESTION
    print(f"[質問] {question}\n")
    messages = [
        {"role": "system", "content": EXECUTIVE_RULES},
        {"role": "user", "content": f"質問：{question}"},
    ]
    places = []                                   # Memory が見た資料のかけら
    for i in range(1, MAX_ASK + 1):
        reply = executive(messages)
        step = read_json(reply)
        if "final" in step:
            print(f"[Executive] まとめた答え:\n{step['final']}")
            summary(i - 1, places)
            return
        ask = step.get("ask")
        if not ask:
            print(f"[Executive] 読めない返事でした: {reply[:200]}")
            break
        print(f"[Executive → Memory {i}回目] {ask}")
        answer, seen = memory(ask)
        print(f"[Memory] {answer}")
        for s in seen:
            print(f"  （見た場所：{short(s)}）")
            if s not in places:
                places.append(s)
        print()
        messages.append({"role": "assistant", "content": json.dumps({"ask": ask}, ensure_ascii=False)})
        messages.append({"role": "user", "content": f"Memory の答え：{answer}\n次はどうしますか？"})
    # 上限まで聞いたら、そこまでの答えでまとめてもらう
    messages.append({"role": "user", "content": "もう Memory には聞けません。ここまでの答えだけで、final を返してください。"})
    step = read_json(executive(messages))
    print(f"[Executive] まとめた答え:\n{step.get('final', '（まとめられませんでした）')}")
    summary(MAX_ASK, places)


def summary(asked, places):
    """4.1（RAGに1回だけ聞いた）と比べるための、まとめの表示"""
    print(f"\n[くらべる] Memory に聞いた回数：{asked}回 ／ 見た資料の場所：{len(places)}か所")


if __name__ == "__main__":
    main()
