# robot_client.py
import asyncio
import json
import os
import sys
import time
from datetime import datetime

from openai import OpenAI
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from state_store import LOG_FILE, edit_state, read_json, write_json_atomic

API_KEY = os.environ.get("AI_ENGINE_TOKEN", "")
BASE_URL = os.environ.get("SAKURA_AI_BASE_URL", "https://api.ai.sakura.ad.jp/v1")
MODEL = os.environ.get("SAKURA_AI_MODEL", "gpt-oss-120b")
MAX_STEPS = 20
HEARTBEAT_INTERVAL = 0.5  # 秒。web_view.py は3秒途切れると「未接続」と判断する

if not API_KEY:
    print("エラー: 環境変数 AI_ENGINE_TOKEN が設定されていません。")
    sys.exit(1)

client = OpenAI(api_key=API_KEY, base_url=BASE_URL)


def append_log(entry_type: str, **kwargs):
    logs = read_json(LOG_FILE, [])
    if not isinstance(logs, list):
        logs = []

    logs.append({
        "time": datetime.now().strftime("%H:%M:%S"),
        "type": entry_type,
        **kwargs,
    })
    write_json_atomic(LOG_FILE, logs, indent=2)


def mcp_tools_to_openai_tools(mcp_tools) -> list[dict]:
    """MCP 2.x の Tool 定義を OpenAI 互換の tools パラメータに変換する"""
    return [
        {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description or "",
                "parameters": tool.input_schema,
            },
        }
        for tool in mcp_tools
    ]


async def run_episode():
    """1回分の探索エピソードを実行する"""
    write_json_atomic(LOG_FILE, [])
    append_log("info", message=f"エージェント実行開始 (model: {MODEL})")

    server_params = StdioServerParameters(
        command=sys.executable,
        args=["robot_server.py"],
    )

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tools_response = await session.list_tools()
            openai_tools = mcp_tools_to_openai_tools(tools_response.tools)
            tool_names = [t.name for t in tools_response.tools]
            print("接続完了。利用可能なMCPツール:", tool_names)
            append_log("info", message=f"MCPツール接続完了: {', '.join(tool_names)}")

            messages = [
                {
                    "role": "system",
                    "content": (
                        "あなたは2Dグリッド上の仮想ロボットを制御するAIエージェントです。"
                        "まず get_sensors で現在位置・障害物・ゴールを確認し、"
                        "move_robot を1ステップずつ呼び出して障害物と壁を避けながらゴールへ到達してください。"
                        "ゴールに到達したら、経路の要約と完了報告を行ってください。"
                    ),
                },
                {
                    "role": "user",
                    "content": "現在の環境を確認し、ゴール (4, 4) までロボットを移動させてください。",
                },
            ]

            for step in range(1, MAX_STEPS + 1):
                # AIの返事を待つ間もハートビートが止まらないよう、別スレッドで呼ぶ
                response = await asyncio.to_thread(
                    client.chat.completions.create,
                    model=MODEL,
                    messages=messages,
                    tools=openai_tools,
                    tool_choice="auto",
                )

                assistant_msg = response.choices[0].message
                messages.append(assistant_msg)

                if not assistant_msg.tool_calls:
                    print("\n=== AIからの最終報告 ===")
                    print(assistant_msg.content)
                    append_log("final", message=assistant_msg.content or "")
                    break

                for tool_call in assistant_msg.tool_calls:
                    func_name = tool_call.function.name
                    try:
                        func_args = json.loads(tool_call.function.arguments or "{}")
                    except json.JSONDecodeError:
                        func_args = None

                    if not isinstance(func_args, dict):
                        # AIが壊れた引数を返したときは止まらず、エラーとしてAIに伝えて直させる
                        print(f"[Client] Step {step}: {func_name} の引数を読めませんでした")
                        func_args = {}
                        result_text = "エラー: 引数をJSONとして読めませんでした。正しいJSONで呼び直してください。"
                    else:
                        print(f"[Client] Step {step}: Calling {func_name}({func_args})")
                        result = await session.call_tool(func_name, arguments=func_args)
                        result_text = "\n".join(
                            c.text for c in result.content if hasattr(c, "text")
                        )

                    short_result = result_text.splitlines()[0] if result_text else ""
                    if len(short_result) > 120:
                        short_result = short_result[:120] + "..."

                    append_log(
                        "tool",
                        step=step,
                        tool=func_name,
                        args=func_args,
                        result=short_result,
                    )

                    messages.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": result_text,
                    })
            else:
                msg = f"上限ステップ数 ({MAX_STEPS}) に達したため終了しました。"
                print(f"\n{msg}")
                append_log("info", message=msg)


async def heartbeat():
    """「生きている」ことを web_view.py に知らせ続ける（エピソード実行中も止めない）"""
    while True:
        with edit_state() as data:
            data["last_heartbeat"] = time.time()
            data["client_connected"] = True
        await asyncio.sleep(HEARTBEAT_INTERVAL)


async def main():
    print("==========================================")
    print("🤖 robot_client.py が待機中で起動しました")
    print("ブラウザで「▶ 実行開始」ボタンを押してください")
    print("終了するには Ctrl+C を押してください")
    print("==========================================")

    # 起動時にステータスを待機中に更新
    with edit_state() as data:
        data["client_running"] = False
        data["client_connected"] = True
        data["start_requested"] = False
        data["last_heartbeat"] = time.time()

    beat = asyncio.create_task(heartbeat())
    try:
        while True:
            # 開始合図の確認と取り消しを、ロックの中で一度に行う
            with edit_state() as data:
                start = bool(data.get("start_requested"))
                if start:
                    data["start_requested"] = False
                    data["client_running"] = True
                    data["x"] = 0
                    data["y"] = 0
                    data["battery"] = 100
                    data["steps"] = 0
                    data["reached_goal"] = False
                    data["last_action"] = "エージェント実行中..."

            if start:
                await run_episode()

                with edit_state() as data:
                    data["client_running"] = False
                print("\n待機状態に戻りました。ブラウザから再実行できます。")

            await asyncio.sleep(0.5)
    finally:
        # Ctrl+C やエラーで終わるときも、web_view.py に「未接続」を知らせる
        beat.cancel()
        with edit_state() as data:
            data["client_connected"] = False
            data["client_running"] = False


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n終了します。")
