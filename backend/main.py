"""
Chess Arena — FastAPI backend.

Run from the backend/ directory:
    uvicorn main:app --reload

Swagger UI:  http://localhost:8000/api/docs
ReDoc:       http://localhost:8000/api/redoc
"""
import json
import uuid

from fastapi import FastAPI, Path, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from models.game import Game
from models.player import Player
from schemas import (
    GameCreatedResponse,
    GameStateResponse,
    JoinedGameResponse,
    PlayerRequest,
    WebSocketProtocolResponse,
)

# ── OpenAPI metadata ──────────────────────────────────────────────────────────

_DESCRIPTION = """\
Real-time two-player chess over WebSocket.
The server is **fully authoritative** — all move validation and game-state
management happen here; clients only render the state they receive.

---

## Board index encoding

The board is a flat **64-element array**.
Index formula: `row × 8 + col`

| Row | Rank | Example squares |
|-----|------|----------------|
| 0   | 8    | a8 = 0, h8 = 7 (Black's back rank) |
| 7   | 1    | a1 = 56, h1 = 63 (White's back rank) |

Important starting squares:

| Square | Index |
|--------|-------|
| White king (e1) | 60 |
| Black king (e8) | 4  |
| White h1 rook   | 63 |
| Black h8 rook   | 7  |

---

## Typical session flow

1. **Create** — `POST /api/games` → receive `game_id` (room code) and color `"white"`
2. **Share** the room code with the opponent out-of-band (chat, clipboard, …)
3. **Join** — opponent calls `POST /api/games/{game_id}/join` → receives color `"black"`
4. **Connect** — each player opens a WebSocket at `ws://{host}/ws/{game_id}/{color}`
5. **Play** — moves are exchanged via WebSocket; see `GET /api/ws-protocol` for the
   full message schema

---

## Interactive docs
- **Swagger UI** → [`/api/docs`](/api/docs)
- **ReDoc**      → [`/api/redoc`](/api/redoc)
- **OpenAPI JSON** → [`/api/openapi.json`](/api/openapi.json)
"""

_TAGS: list[dict] = [
    {
        "name": "Games",
        "description": "Create and join game rooms.",
    },
    {
        "name": "State",
        "description": (
            "Read current board state. Useful for page-refresh reconnection "
            "before re-opening the WebSocket."
        ),
    },
    {
        "name": "WebSocket",
        "description": (
            "Real-time gameplay channel. Open **after** joining via "
            "`POST /api/games/{game_id}/join`. "
            "Full message schema available at `GET /api/ws-protocol`."
        ),
    },
]

app = FastAPI(
    title="Chess Arena API",
    description=_DESCRIPTION,
    version="1.0.0",
    contact={
        "name": "Chess Arena on GitHub",
        "url": "https://github.com/Chirag-newdev/tictactoe",
    },
    license_info={"name": "MIT"},
    openapi_tags=_TAGS,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── In-memory store ───────────────────────────────────────────────────────────

games: dict[str, Game] = {}
connections: dict[str, dict[str, WebSocket]] = {}  # game_id → {color → ws}


# ── Internal helpers ──────────────────────────────────────────────────────────

async def _broadcast(game_id: str, message: dict) -> None:
    """Send a JSON message to every connected player in a room."""
    dead: list[str] = []
    for color, ws in connections.get(game_id, {}).items():
        try:
            await ws.send_text(json.dumps(message))
        except Exception:
            dead.append(color)
    for color in dead:
        connections[game_id].pop(color, None)


# ── REST endpoints ────────────────────────────────────────────────────────────

@app.post(
    "/api/games",
    response_model=GameCreatedResponse,
    response_model_by_alias=True,
    status_code=201,
    tags=["Games"],
    summary="Create a new game room",
    description=(
        "Creates a new game and registers the caller as the **White** player. "
        "Returns an 8-character `game_id` (room code) that the White player "
        "shares with their opponent so they can join via "
        "`POST /api/games/{game_id}/join`."
    ),
    responses={
        201: {"description": "Game created; caller plays White."},
    },
)
async def create_game(req: PlayerRequest) -> GameCreatedResponse:
    game_id = uuid.uuid4().hex[:8]
    game = Game(game_id)
    game.add_player(Player(req.name, "white"))
    games[game_id] = game
    connections[game_id] = {}
    return GameCreatedResponse(game_id=game_id, color="white")


@app.post(
    "/api/games/{game_id}/join",
    response_model=JoinedGameResponse,
    response_model_by_alias=True,
    status_code=200,
    tags=["Games"],
    summary="Join an existing game as Black",
    description=(
        "Registers the caller as the **Black** player in the specified game room. "
        "After joining, both players should open the WebSocket connection at "
        "`ws://{host}/ws/{game_id}/{color}` to begin play."
    ),
    responses={
        200: {"description": "Successfully joined; caller plays Black."},
        404: {"description": "No game found with the given `game_id`."},
        409: {"description": "The game already has two players."},
    },
)
async def join_game(
    game_id: str = Path(
        ...,
        description="8-character room code received from the game creator.",
        examples=["a1b2c3d4"],
        min_length=8,
        max_length=8,
    ),
    req: PlayerRequest = ...,
) -> JoinedGameResponse:
    if game_id not in games:
        raise HTTPException(status_code=404, detail="Game not found.")
    game = games[game_id]
    if game.is_full():
        raise HTTPException(status_code=409, detail="Game is full.")
    game.add_player(Player(req.name, "black"))
    return JoinedGameResponse(game_id=game_id, color="black")


@app.get(
    "/api/games/{game_id}/state",
    response_model=GameStateResponse,
    response_model_by_alias=True,
    tags=["State"],
    summary="Get current board state",
    description=(
        "Returns a snapshot of the full game state. "
        "Useful for reconnection — fetch this after a page refresh before "
        "re-opening the WebSocket so the board can be rendered immediately. "
        "The WebSocket also sends the same state object on every move."
    ),
    responses={
        200: {"description": "Current game state."},
        404: {"description": "No game found with the given `game_id`."},
    },
)
async def get_state(
    game_id: str = Path(
        ...,
        description="8-character room code.",
        examples=["a1b2c3d4"],
        min_length=8,
        max_length=8,
    ),
) -> dict:
    if game_id not in games:
        raise HTTPException(status_code=404, detail="Game not found.")
    return games[game_id].to_state_dict()


@app.get(
    "/api/ws-protocol",
    response_model=WebSocketProtocolResponse,
    response_model_by_alias=True,
    tags=["WebSocket"],
    summary="WebSocket message protocol reference",
    description=(
        "Returns a machine-readable description of every message type that "
        "can be sent over the WebSocket channel. "
        "OpenAPI 3.x does not have a standard way to document WebSocket endpoints, "
        "so this REST endpoint serves as the canonical protocol reference."
    ),
)
async def ws_protocol() -> dict:
    return {
        "endpoint_pattern": "ws://{host}/ws/{game_id}/{color}",
        "path_parameters": {
            "game_id": "8-character room code from POST /api/games.",
            "color": "'white' or 'black' — must match the color returned by create/join.",
        },
        "notes": [
            "Connect only after the REST join step; the server closes the socket immediately "
            "if the game_id is unknown or the color is invalid.",
            "When the second player connects, the server broadcasts the full state to both "
            "players so the 'waiting' screen clears automatically.",
            "All JSON is UTF-8. Unknown message types are silently ignored.",
        ],
        "client_to_server": {
            "get_legal_moves": {
                "description": (
                    "Request the set of legal destination squares for the piece on `idx`. "
                    "Only honoured when it is the sender's turn and the piece belongs to them."
                ),
                "schema": {
                    "type": {"const": "get_legal_moves"},
                    "idx": {"type": "integer", "minimum": 0, "maximum": 63,
                            "description": "Board index of the piece to query."},
                },
                "example": {"type": "get_legal_moves", "idx": 52},
            },
            "make_move": {
                "description": (
                    "Submit a move. The server validates legality; if illegal an `error` "
                    "message is returned. On success, a `state` message is broadcast to both "
                    "players, followed by `game_over` if the game has ended."
                ),
                "schema": {
                    "type": {"const": "make_move"},
                    "from": {"type": "integer", "minimum": 0, "maximum": 63,
                             "description": "Source square index."},
                    "to": {"type": "integer", "minimum": 0, "maximum": 63,
                           "description": "Destination square index."},
                    "promotion": {
                        "type": ["string", "null"],
                        "enum": ["queen", "rook", "bishop", "knight", None],
                        "description": (
                            "Required when a pawn reaches the back rank. "
                            "Null for all other moves."
                        ),
                    },
                },
                "example": {"type": "make_move", "from": 52, "to": 36, "promotion": None},
            },
        },
        "server_to_client": {
            "state": {
                "description": (
                    "Full authoritative board state. Sent on connect (with `your_color` field), "
                    "after every legal move, and when the second player joins. "
                    "Shape matches the `GameStateResponse` schema from `GET /api/games/{game_id}/state`."
                ),
                "schema": {
                    "type": {"const": "state"},
                    "state": {"$ref": "#/components/schemas/GameStateResponse"},
                    "your_color": {
                        "type": ["string", "null"],
                        "description": "Only present on the initial connection message.",
                    },
                },
                "example": {
                    "type": "state",
                    "your_color": "white",
                    "state": {
                        "turn": "white", "in_check": False, "result": None,
                        "winner": None, "both_players_joined": False,
                        "en_passant_target": None,
                        "castling_rights": {"wK": True, "wQ": True, "bK": True, "bQ": True},
                        "last_move": None,
                        "board": ["<64 elements — null or {type, color}>"],
                    },
                },
            },
            "legal_moves": {
                "description": (
                    "Response to a `get_legal_moves` request. "
                    "`moves` is the deduplicated list of reachable square indices "
                    "(used for highlighting). `move_objects` contains the full move "
                    "descriptors including promotion variants."
                ),
                "schema": {
                    "type": {"const": "legal_moves"},
                    "idx": {"type": "integer", "description": "The queried square."},
                    "moves": {"type": "array", "items": {"type": "integer"},
                              "description": "Unique destination indices."},
                    "move_objects": {
                        "type": "array",
                        "description": "Full move objects (includes promotion/castle/ep flags).",
                    },
                },
                "example": {
                    "type": "legal_moves", "idx": 52,
                    "moves": [44, 36],
                    "move_objects": [
                        {"from": 52, "to": 44, "promotion": None},
                        {"from": 52, "to": 36, "promotion": None},
                    ],
                },
            },
            "game_over": {
                "description": (
                    "Broadcast to both players when the game ends. "
                    "Sent immediately after the `state` broadcast for the final move."
                ),
                "schema": {
                    "type": {"const": "game_over"},
                    "result": {"enum": ["checkmate", "stalemate"]},
                    "winner": {"type": ["string", "null"], "enum": ["white", "black", None]},
                },
                "example": {"type": "game_over", "result": "checkmate", "winner": "white"},
            },
            "error": {
                "description": "Sent only to the player who triggered the error.",
                "schema": {
                    "type": {"const": "error"},
                    "message": {"type": "string"},
                },
                "example": {"type": "error", "message": "Illegal move"},
            },
            "opponent_disconnected": {
                "description": "Sent when the opponent closes their WebSocket connection.",
                "schema": {"type": {"const": "opponent_disconnected"}},
                "example": {"type": "opponent_disconnected"},
            },
        },
    }


# ── WebSocket endpoint ────────────────────────────────────────────────────────

@app.websocket("/ws/{game_id}/{color}")
async def ws_endpoint(websocket: WebSocket, game_id: str, color: str) -> None:
    """
    Real-time gameplay channel.

    - Connect **after** both players have completed the REST join flow.
    - Send JSON messages as documented in `GET /api/ws-protocol`.
    - The server closes the socket (code 4004) if the `game_id` is unknown
      or `color` is not `"white"` or `"black"`.
    """
    if game_id not in games or color not in ("white", "black"):
        await websocket.close(code=4004)
        return

    game = games[game_id]
    await websocket.accept()
    connections[game_id][color] = websocket

    # Send initial state; include this player's color so the client can store it
    await websocket.send_text(json.dumps({
        "type": "state",
        "state": game.to_state_dict(),
        "your_color": color,
    }))

    # When both players are connected, broadcast so the "waiting" screen clears
    if len(connections[game_id]) == 2:
        await _broadcast(game_id, {"type": "state", "state": game.to_state_dict()})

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
                        "type": "legal_moves", "idx": idx,
                        "moves": [], "move_objects": [],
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
                    await _broadcast(game_id, {"type": "state", "state": state})
                    if game.result:
                        await _broadcast(game_id, {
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


# ── Static frontend — must be LAST so API routes take precedence ──────────────
app.mount("/", StaticFiles(directory="../frontend", html=True), name="static")
