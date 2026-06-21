import json
import uuid
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from models.game import Game
from models.player import Player

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

games: dict[str, Game] = {}
# game_id → { color → WebSocket }
connections: dict[str, dict[str, WebSocket]] = {}


class PlayerRequest(BaseModel):
    name: str = "Player"


async def broadcast(game_id: str, message: dict) -> None:
    dead = []
    for color, ws in connections.get(game_id, {}).items():
        try:
            await ws.send_text(json.dumps(message))
        except Exception:
            dead.append(color)
    for color in dead:
        connections[game_id].pop(color, None)


@app.post("/api/games")
async def create_game(req: PlayerRequest):
    game_id = uuid.uuid4().hex[:8]
    game = Game(game_id)
    game.add_player(Player(req.name, "white"))
    games[game_id] = game
    connections[game_id] = {}
    return {"game_id": game_id, "color": "white"}


@app.post("/api/games/{game_id}/join")
async def join_game(game_id: str, req: PlayerRequest):
    if game_id not in games:
        raise HTTPException(404, "Game not found")
    game = games[game_id]
    if game.is_full():
        raise HTTPException(409, "Game is full")
    game.add_player(Player(req.name, "black"))
    return {"game_id": game_id, "color": "black"}


@app.get("/api/games/{game_id}/state")
async def get_state(game_id: str):
    if game_id not in games:
        raise HTTPException(404, "Game not found")
    return games[game_id].to_state_dict()


@app.websocket("/ws/{game_id}/{color}")
async def ws_endpoint(websocket: WebSocket, game_id: str, color: str):
    if game_id not in games or color not in ("white", "black"):
        await websocket.close(code=4004)
        return

    game = games[game_id]
    await websocket.accept()
    connections[game_id][color] = websocket

    # Send initial state with this player's color
    await websocket.send_text(json.dumps({
        "type": "state",
        "state": game.to_state_dict(),
        "your_color": color,
    }))

    # When both players are connected, broadcast so White's "waiting" screen clears
    if len(connections[game_id]) == 2:
        await broadcast(game_id, {"type": "state", "state": game.to_state_dict()})

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                continue

            msg_type = msg.get("type", "")

            if msg_type == "get_legal_moves":
                idx = msg.get("idx")
                if not isinstance(idx, int) or not (0 <= idx < 64):
                    continue
                piece = game.board.squares[idx]
                if piece and piece.color == color and color == game.turn:
                    moves = game.board.get_legal_moves(idx)
                    to_set = list({m["to"] for m in moves})
                    await websocket.send_text(json.dumps({
                        "type": "legal_moves",
                        "idx": idx,
                        "moves": to_set,
                        "move_objects": moves,
                    }))
                else:
                    await websocket.send_text(json.dumps({
                        "type": "legal_moves", "idx": idx, "moves": [], "move_objects": [],
                    }))

            elif msg_type == "make_move":
                result = game.make_move(color, {
                    "from": msg.get("from"),
                    "to": msg.get("to"),
                    "promotion": msg.get("promotion"),
                })
                if "error" in result:
                    await websocket.send_text(json.dumps({
                        "type": "error", "message": result["error"],
                    }))
                else:
                    state = game.to_state_dict()
                    await broadcast(game_id, {"type": "state", "state": state})
                    if game.result:
                        await broadcast(game_id, {
                            "type": "game_over",
                            "result": game.result,
                            "winner": game.winner,
                        })

    except WebSocketDisconnect:
        connections[game_id].pop(color, None)
        opponent = "black" if color == "white" else "white"
        opp_ws = connections[game_id].get(opponent)
        if opp_ws:
            try:
                await opp_ws.send_text(json.dumps({"type": "opponent_disconnected"}))
            except Exception:
                pass


# Serve frontend — must be LAST so API routes take precedence
app.mount("/", StaticFiles(directory="../frontend", html=True), name="static")
