# robot_server.py
import sys
from mcp.server.mcpserver import MCPServer

from state_store import edit_state, read_state

mcp = MCPServer("VirtualRobot")

GRID_SIZE = 5
DEFAULT_OBSTACLES = {(2, 1), (2, 2), (3, 3), (1, 3)}
GOAL = (4, 4)


def load_initial_obstacles() -> set[tuple[int, int]]:
    """robot_state.json があれば、ブラウザで編集された障害物リストを読み込む"""
    data = read_state()
    if "obstacles" in data:
        return {tuple(o) for o in data["obstacles"]}
    return set(DEFAULT_OBSTACLES)


OBSTACLES = load_initial_obstacles()

state = {
    "x": 0,
    "y": 0,
    "battery": 100,
    "steps": 0,
    "last_action": "起動完了。探索を開始します...",
    "reached_goal": False,
}

DIRECTIONS = {
    "N": (0, -1),
    "S": (0, 1),
    "E": (1, 0),
    "W": (-1, 0),
}


def save_state():
    """現在のロボットとグリッドの状態をJSONファイルに保存する

    ファイル全体を置き換えず、ロボットの項目だけを書き換える。
    robot_client.py が書いた client_running や last_heartbeat を消さないため。
    """
    with edit_state() as data:
        data.update(state)
        data["grid_size"] = GRID_SIZE
        data["goal"] = list(GOAL)
        data["obstacles"] = [list(o) for o in sorted(OBSTACLES)]


def render_grid() -> str:
    lines = []
    for y in range(GRID_SIZE):
        row = []
        for x in range(GRID_SIZE):
            if (x, y) == (state["x"], state["y"]):
                row.append("R")
            elif (x, y) == GOAL:
                row.append("G")
            elif (x, y) in OBSTACLES:
                row.append("#")
            else:
                row.append(".")
        lines.append(" ".join(row))
    return "\n".join(lines)


@mcp.tool()
def get_sensors() -> dict:
    """ロボットの現在位置、ゴール位置、障害物座標、バッテリー残量を取得する。"""
    x, y = state["x"], state["y"]
    surroundings = {}
    for d, (dx, dy) in DIRECTIONS.items():
        nx, ny = x + dx, y + dy
        if not (0 <= nx < GRID_SIZE and 0 <= ny < GRID_SIZE):
            surroundings[d] = "wall"
        elif (nx, ny) in OBSTACLES:
            surroundings[d] = "obstacle"
        elif (nx, ny) == GOAL:
            surroundings[d] = "goal"
        else:
            surroundings[d] = "clear"

    return {
        "position": {"x": x, "y": y},
        "goal": {"x": GOAL[0], "y": GOAL[1]},
        "battery": state["battery"],
        "steps": state["steps"],
        "surroundings": surroundings,
        "all_obstacles": [{"x": ox, "y": oy} for ox, oy in sorted(OBSTACLES)],
        "grid_view": render_grid(),
    }


@mcp.tool()
def move_robot(direction: str) -> str:
    """ロボットを1マス移動させる (direction: 'N', 'S', 'E', 'W')"""
    d = direction.upper().strip()
    if d not in DIRECTIONS:
        return f"エラー: 無効な方向 '{direction}' です。N, S, E, W のいずれかを指定してください。"

    if state["battery"] <= 10:
        state["last_action"] = "安全停止（バッテリー低下）"
        save_state()
        return "エラー: バッテリー残量が10%以下のため移動を拒否しました（安全保護）。"

    dx, dy = DIRECTIONS[d]
    nx, ny = state["x"] + dx, state["y"] + dy

    if not (0 <= nx < GRID_SIZE and 0 <= ny < GRID_SIZE):
        state["last_action"] = f"壁に衝突 ({d})"
        save_state()
        return f"衝突エラー: ({nx}, {ny}) はグリッド外の壁です。\n{render_grid()}"

    if (nx, ny) in OBSTACLES:
        state["last_action"] = f"障害物に衝突 ({d})"
        save_state()
        return f"衝突エラー: ({nx}, {ny}) には障害物があります。\n{render_grid()}"

    state["x"] = nx
    state["y"] = ny
    state["battery"] = max(0, state["battery"] - 5)
    state["steps"] += 1
    state["reached_goal"] = (nx, ny) == GOAL
    state["last_action"] = "ゴール到達！" if state["reached_goal"] else f"移動: {d}"
    save_state()

    print(f"\n[Server Step {state['steps']}] Move {d} -> ({nx}, {ny}) | Battery: {state['battery']}%", file=sys.stderr)
    print(render_grid(), file=sys.stderr)

    return f"{state['last_action']} 現在位置: ({nx}, {ny}), バッテリー: {state['battery']}%\n{render_grid()}"


if __name__ == "__main__":
    save_state()
    mcp.run(transport="stdio")

