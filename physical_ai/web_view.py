# web_view.py
import time
from flask import Flask, jsonify, render_template_string, request

from state_store import LOG_FILE, STATE_FILE, edit_state, read_json, write_json_atomic
from state_store import read_state as _read_state

app = Flask(__name__)

DEFAULT_STATE = {
    "x": 0,
    "y": 0,
    "battery": 100,
    "steps": 0,
    "grid_size": 5,
    "goal": [4, 4],
    "obstacles": [[1, 3], [2, 1], [2, 2], [3, 3]],
    "last_action": "マス目をクリックして障害物を編集できます",
    "reached_goal": False,
    "start_requested": False,
    "client_running": False,
    "client_connected": False,
    "last_heartbeat": 0,
}


def read_state() -> dict:
    return _read_state(DEFAULT_STATE)


def read_logs() -> list:
    logs = read_json(LOG_FILE, [])
    return logs if isinstance(logs, list) else []


def is_client_online(data: dict) -> bool:
    """直近3秒以内に robot_client.py からハートビートがあれば接続中とみなす"""
    return bool(data.get("client_connected")) and (time.time() - data.get("last_heartbeat", 0) < 3.0)


def is_running(data: dict) -> bool:
    """実行中か。robot_client.py が落ちて client_running が残っても、接続が切れていれば実行中としない"""
    return bool(data.get("client_running")) and is_client_online(data)


HTML = """
<!DOCTYPE html>
<html lang="ja">
<head>
  <meta charset="UTF-8" />
  <title>フィジカルAI 仮想ロボットビューア</title>
  <style>
    * { box-sizing: border-box; }
    body {
      font-family: system-ui, sans-serif;
      background: #0f172a;
      color: #f8fafc;
      margin: 0;
      padding: 24px;
      display: flex;
      flex-direction: column;
      align-items: center;
    }
    h1 { font-size: 1.35rem; margin: 0 0 14px; }
    .status-bar {
      display: flex;
      gap: 20px;
      background: #1e293b;
      padding: 10px 22px;
      border-radius: 10px;
      margin-bottom: 16px;
      font-size: 0.95rem;
      align-items: center;
    }
    .conn-badge {
      padding: 3px 10px;
      border-radius: 999px;
      font-size: 0.8rem;
      font-weight: 600;
    }
    .conn-badge.online { background: #166534; color: #bbf7d0; }
    .conn-badge.offline { background: #991b1b; color: #fecaca; }
    .controls {
      display: flex;
      gap: 12px;
      margin-bottom: 20px;
    }
    button {
      padding: 10px 18px;
      border: none;
      border-radius: 8px;
      font-size: 0.95rem;
      font-weight: 600;
      cursor: pointer;
    }
    button:disabled { opacity: 0.45; cursor: not-allowed; }
    .btn-run { background: #2563eb; color: #fff; }
    .btn-reset { background: #475569; color: #fff; }

    .workspace {
      display: flex;
      gap: 24px;
      align-items: flex-start;
      flex-wrap: wrap;
      justify-content: center;
      width: 100%;
      max-width: 1040px;
    }
    .left-panel {
      display: flex;
      flex-direction: column;
      align-items: center;
    }
    .grid {
      display: grid;
      gap: 6px;
      background: #334155;
      padding: 10px;
      border-radius: 12px;
    }
    .cell {
      width: 72px;
      height: 72px;
      background: #1e293b;
      border-radius: 8px;
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 2rem;
      cursor: pointer;
      user-select: none;
      transition: background 0.2s ease;
    }
    .cell:hover { outline: 2px solid #38bdf8; }
    .cell.obstacle { background: #475569; }
    .cell.goal { background: #14532d; cursor: default; }
    .cell.robot { background: #1d4ed8; }
    .cell.robot-goal { background: #16a34a; }
    .action-log {
      margin-top: 14px;
      font-size: 1rem;
      color: #38bdf8;
    }
    .hint {
      margin-top: 6px;
      font-size: 0.8rem;
      color: #94a3b8;
    }

    .log-panel {
      flex: 1;
      min-width: 340px;
      max-width: 540px;
      height: 440px;
      background: #1e293b;
      border: 1px solid #334155;
      border-radius: 12px;
      display: flex;
      flex-direction: column;
      overflow: hidden;
    }
    .log-header {
      padding: 10px 16px;
      background: #0b1120;
      font-weight: 600;
      font-size: 0.9rem;
      border-bottom: 1px solid #334155;
      display: flex;
      justify-content: space-between;
    }
    .log-list {
      flex: 1;
      overflow-y: auto;
      padding: 12px;
      display: flex;
      flex-direction: column;
      gap: 10px;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.82rem;
    }
    .log-item {
      background: #0f172a;
      border-left: 3px solid #64748b;
      padding: 8px 10px;
      border-radius: 6px;
      line-height: 1.45;
      white-space: pre-wrap;
      word-break: break-word;
    }
    .log-item.tool { border-left-color: #38bdf8; }
    .log-item.final { border-left-color: #22c55e; background: #052e16; }
    .log-item.info { border-left-color: #94a3b8; color: #cbd5e1; }
    .badge {
      display: inline-block;
      background: #1d4ed8;
      color: #fff;
      padding: 1px 6px;
      border-radius: 4px;
      font-size: 0.72rem;
      margin-right: 6px;
    }
    .badge.sensor { background: #0d9488; }
    .args { color: #facc15; }
    .res { color: #94a3b8; margin-top: 4px; }
  </style>
</head>
<body>
  <h1>🤖 フィジカルAI 仮想ロボットビューア (MCPServer + さくらのAI Engine)</h1>
  <div class="status-bar">
    <div><span id="conn-badge" class="conn-badge offline">robot_client.py 未接続</span></div>
    <div>位置: <strong id="pos">-</strong></div>
    <div>ステップ: <strong id="steps">0</strong></div>
    <div>バッテリー: <strong id="battery">100</strong>%</div>
    <div>状態: <strong id="run-status">停止中</strong></div>
  </div>
  <div class="controls">
    <button id="btn-run" class="btn-run" onclick="runAgent()">▶ エージェント実行開始</button>
    <button id="btn-reset" class="btn-reset" onclick="resetRobot()">↺ 位置リセット</button>
  </div>

  <div class="workspace">
    <div class="left-panel">
      <div id="grid" class="grid"></div>
      <div class="action-log" id="action">待機中...</div>
      <div class="hint">※ 停止中にマスをクリックすると障害物を編集できます。</div>
    </div>

    <div class="log-panel">
      <div class="log-header">
        <span>MCP ツール呼び出し履歴</span>
        <span id="log-count">0 件</span>
      </div>
      <div id="log-list" class="log-list">
        <div class="log-item info">別ターミナルで python robot_client.py を起動してから「▶ エージェント実行開始」を押してください。</div>
      </div>
    </div>
  </div>

  <script>
    let lastLogCount = -1;

    function escapeHtml(text) {
      const div = document.createElement('div');
      div.textContent = text;
      return div.innerHTML;
    }

    async function toggleObstacle(x, y) {
      const res = await fetch('/api/toggle_obstacle', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ x, y })
      });
      if (!res.ok) {
        const err = await res.json();
        document.getElementById('action').textContent = err.error || '編集できません';
      }
      update();
    }

    async function runAgent() {
      lastLogCount = -1;
      const res = await fetch('/api/run', { method: 'POST' });
      const data = await res.json();
      if (!res.ok) {
        document.getElementById('action').textContent = data.error || '開始エラー';
      }
      update();
    }

    async function resetRobot() {
      await fetch('/api/reset', { method: 'POST' });
      update();
    }

    function renderLogs(logs) {
      const list = document.getElementById('log-list');
      document.getElementById('log-count').textContent = `${logs.length} 件`;

      if (logs.length === lastLogCount) return;
      lastLogCount = logs.length;

      if (logs.length === 0) {
        list.innerHTML = '<div class="log-item info">ログはまだありません。</div>';
        return;
      }

      list.innerHTML = logs.map(item => {
        if (item.type === 'tool') {
          const isSensor = item.tool === 'get_sensors';
          const badgeClass = isSensor ? 'badge sensor' : 'badge';
          const argsStr = escapeHtml(JSON.stringify(item.args || {}));
          const resStr = escapeHtml(item.result || '');
          return `
            <div class="log-item tool">
              <div><span class="${badgeClass}">${escapeHtml(item.tool)}</span><strong>Step ${item.step}</strong> (${escapeHtml(item.time)})</div>
              <div class="args">args: ${argsStr}</div>
              ${resStr ? `<div class="res">→ ${resStr}</div>` : ''}
            </div>`;
        } else if (item.type === 'final') {
          return `
            <div class="log-item final">
              <div><strong>✅ AI 最終報告</strong> (${escapeHtml(item.time)})</div>
              <div style="margin-top:4px;">${escapeHtml(item.message || '')}</div>
            </div>`;
        } else {
          return `<div class="log-item info">[${escapeHtml(item.time)}] ${escapeHtml(item.message || '')}</div>`;
        }
      }).join('');

      list.scrollTop = list.scrollHeight;
    }

    async function update() {
      try {
        const res = await fetch('/api/state');
        const data = await res.json();
        const size = data.grid_size || 5;
        const online = Boolean(data.client_online);
        const running = Boolean(data.running);

        const badge = document.getElementById('conn-badge');
        badge.textContent = online ? 'robot_client.py 接続中' : 'robot_client.py 未接続';
        badge.className = 'conn-badge ' + (online ? 'online' : 'offline');

        document.getElementById('pos').textContent = `(${data.x}, ${data.y})`;
        document.getElementById('steps').textContent = data.steps;
        document.getElementById('battery').textContent = data.battery;
        document.getElementById('action').textContent = data.last_action;
        document.getElementById('run-status').textContent = running ? '実行中...' : (online ? '待機中' : '未接続');

        document.getElementById('btn-run').disabled = !online || running;
        document.getElementById('btn-reset').disabled = running;

        const grid = document.getElementById('grid');
        grid.style.gridTemplateColumns = `repeat(${size}, 72px)`;
        grid.innerHTML = '';

        const obstacles = new Set((data.obstacles || []).map(o => `${o[0]},${o[1]}`));
        const goalKey = `${data.goal[0]},${data.goal[1]}`;
        const robotKey = `${data.x},${data.y}`;

        for (let y = 0; y < size; y++) {
          for (let x = 0; x < size; x++) {
            const key = `${x},${y}`;
            const cell = document.createElement('div');
            cell.className = 'cell';

            if (key === robotKey && key === goalKey) {
              cell.classList.add('robot-goal');
              cell.textContent = '🎉';
            } else if (key === robotKey) {
              cell.classList.add('robot');
              cell.textContent = '🤖';
            } else if (key === goalKey) {
              cell.classList.add('goal');
              cell.textContent = '🏁';
            } else if (obstacles.has(key)) {
              cell.classList.add('obstacle');
              cell.textContent = '🧱';
            }

            if (!running) {
              cell.onclick = () => toggleObstacle(x, y);
            }
            grid.appendChild(cell);
          }
        }

        renderLogs(data.logs || []);
      } catch (e) {
        console.error(e);
      }
    }

    update();
    setInterval(update, 500);
  </script>
</body>
</html>
"""


@app.route("/")
def index():
    return render_template_string(HTML)


@app.route("/api/state")
def get_state():
    data = read_state()
    data["client_online"] = is_client_online(data)
    data["running"] = is_running(data)
    data["logs"] = read_logs()
    return jsonify(data)


@app.route("/api/toggle_obstacle", methods=["POST"])
def toggle_obstacle():
    body = request.get_json(silent=True) or {}
    x, y = body.get("x"), body.get("y")

    with edit_state(DEFAULT_STATE) as data:
        if is_running(data):
            return jsonify({"error": "エージェント実行中は障害物を変更できません"}), 409

        goal = data.get("goal", [4, 4])
        if (x, y) == (0, 0) or [x, y] == goal:
            return jsonify({"error": "スタート地点とゴール地点には障害物を置けません"}), 400

        obs = {tuple(o) for o in data.get("obstacles", [])}
        if (x, y) in obs:
            obs.remove((x, y))
            msg = f"障害物を削除しました: ({x}, {y})"
        else:
            obs.add((x, y))
            msg = f"障害物を追加しました: ({x}, {y})"

        data["obstacles"] = [list(o) for o in sorted(obs)]
        data["last_action"] = msg
    return jsonify(data)


@app.route("/api/reset", methods=["POST"])
def reset_robot():
    with edit_state(DEFAULT_STATE) as data:
        if is_running(data):
            return jsonify({"error": "実行中はリセットできません"}), 409

        data["x"] = 0
        data["y"] = 0
        data["battery"] = 100
        data["steps"] = 0
        data["reached_goal"] = False
        data["start_requested"] = False
        data["last_action"] = "ロボットの位置を (0, 0) にリセットしました"
    write_json_atomic(LOG_FILE, [])
    return jsonify(data)


@app.route("/api/run", methods=["POST"])
def run_agent():
    with edit_state(DEFAULT_STATE) as data:
        if not is_client_online(data):
            return jsonify({"error": "先に別ターミナルで python robot_client.py を起動してください"}), 409
        if data.get("client_running"):
            return jsonify({"error": "すでに実行中です"}), 409

        data["start_requested"] = True
        data["last_action"] = "robot_client.py へ開始合図を送りました..."
    return jsonify({"status": "requested"})


if __name__ == "__main__":
    if not STATE_FILE.exists():
        with edit_state(DEFAULT_STATE):
            pass
    if not LOG_FILE.exists():
        write_json_atomic(LOG_FILE, [])
    app.run(host="127.0.0.1", port=5000, debug=False)

