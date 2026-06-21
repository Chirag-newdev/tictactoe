"""
Pydantic schemas for request/response validation and OpenAPI documentation.
"""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


# ── Requests ─────────────────────────────────────────────────────────────────

class PlayerRequest(BaseModel):
    name: str = Field(
        "Player",
        max_length=40,
        description="Display name shown to the opponent.",
        examples=["Alice"],
    )

    model_config = ConfigDict(
        json_schema_extra={"example": {"name": "Alice"}}
    )


# ── Shared sub-models ─────────────────────────────────────────────────────────

class PieceInfo(BaseModel):
    type: Literal["pawn", "knight", "bishop", "rook", "queen", "king"] = Field(
        ..., description="Piece type."
    )
    color: Literal["white", "black"] = Field(..., description="Piece color.")

    model_config = ConfigDict(
        json_schema_extra={"example": {"type": "pawn", "color": "white"}}
    )


class CastlingRights(BaseModel):
    wK: bool = Field(..., description="White may still castle kingside (h1 rook unmoved).")
    wQ: bool = Field(..., description="White may still castle queenside (a1 rook unmoved).")
    bK: bool = Field(..., description="Black may still castle kingside (h8 rook unmoved).")
    bQ: bool = Field(..., description="Black may still castle queenside (a8 rook unmoved).")

    model_config = ConfigDict(
        json_schema_extra={"example": {"wK": True, "wQ": True, "bK": True, "bQ": False}}
    )


class MoveInfo(BaseModel):
    """Representation of a single half-move (ply) as stored in move history."""

    model_config = ConfigDict(
        populate_by_name=True,
        json_schema_extra={
            "example": {
                "from": 52, "to": 36,
                "promotion": None, "is_castle": None, "is_en_passant": False,
            }
        },
    )

    from_: int = Field(
        ...,
        alias="from",
        ge=0, le=63,
        description="Source square index (0 = a8, 63 = h1).",
    )
    to: int = Field(
        ...,
        ge=0, le=63,
        description="Destination square index.",
    )
    promotion: Optional[Literal["queen", "rook", "bishop", "knight"]] = Field(
        None,
        description="Piece the pawn was promoted to, if applicable.",
    )
    is_castle: Optional[Literal["kingside", "queenside"]] = Field(
        None,
        description="Set when the move is a castling move.",
    )
    is_en_passant: bool = Field(
        False,
        description="True when this is an en passant capture.",
    )


# ── Responses ─────────────────────────────────────────────────────────────────

class GameCreatedResponse(BaseModel):
    game_id: str = Field(
        ...,
        description="8-character hex room code. Share this with your opponent.",
        examples=["a1b2c3d4"],
    )
    color: Literal["white"] = Field(
        "white",
        description="The creator always plays White.",
    )

    model_config = ConfigDict(
        json_schema_extra={"example": {"game_id": "a1b2c3d4", "color": "white"}}
    )


class JoinedGameResponse(BaseModel):
    game_id: str = Field(..., description="The room code of the joined game.", examples=["a1b2c3d4"])
    color: Literal["black"] = Field(
        "black",
        description="The joining player always plays Black.",
    )

    model_config = ConfigDict(
        json_schema_extra={"example": {"game_id": "a1b2c3d4", "color": "black"}}
    )


class GameStateResponse(BaseModel):
    """
    Full authoritative board state. Broadcast to both players after every move
    and on WebSocket connection.
    """

    board: list[Optional[PieceInfo]] = Field(
        ...,
        min_length=64,
        max_length=64,
        description=(
            "64-element array. Index formula: `row × 8 + col`. "
            "Row 0 is rank 8 (Black's back rank; a8=0 … h8=7), "
            "row 7 is rank 1 (White's back rank; a1=56 … h1=63). "
            "`null` means the square is empty."
        ),
    )
    turn: Literal["white", "black"] = Field(
        ...,
        description="Color whose turn it is to move.",
    )
    castling_rights: CastlingRights = Field(
        ...,
        description="Remaining castling rights for each side.",
    )
    en_passant_target: Optional[int] = Field(
        None,
        ge=0, le=63,
        description=(
            "Square index a pawn may capture into via en passant this half-move, "
            "or null if not available. Set only immediately after a double pawn push."
        ),
    )
    result: Optional[Literal["checkmate", "stalemate"]] = Field(
        None,
        description="Game result once the game ends; null while in progress.",
    )
    winner: Optional[Literal["white", "black"]] = Field(
        None,
        description="Winning color on checkmate; null on stalemate or while in progress.",
    )
    in_check: bool = Field(
        ...,
        description="True if the side to move is currently in check.",
    )
    last_move: Optional[MoveInfo] = Field(
        None,
        description="The most recently played move (for UI highlighting), or null at game start.",
    )
    both_players_joined: bool = Field(
        ...,
        description=(
            "False while waiting for the second player to call "
            "`POST /api/games/{game_id}/join`. "
            "Moves are only accepted once this is true."
        ),
    )

    model_config = ConfigDict(populate_by_name=True)


# ── WebSocket protocol reference document ─────────────────────────────────────

class WsMessageField(BaseModel):
    description: str
    schema_: dict[str, Any] = Field(..., alias="schema")
    example: dict[str, Any]

    model_config = ConfigDict(populate_by_name=True)


class WebSocketProtocolResponse(BaseModel):
    """
    Human-readable / machine-readable reference for the WebSocket message protocol.
    Included here because OpenAPI does not have a standard way to document WebSocket
    endpoints.
    """

    endpoint_pattern: str = Field(
        ...,
        description="URL pattern for the WebSocket connection.",
        examples=["ws://localhost:8000/ws/{game_id}/{color}"],
    )
    path_parameters: dict[str, str] = Field(
        ...,
        description="Description of each path segment.",
    )
    notes: list[str] = Field(..., description="Important behavioural notes.")
    client_to_server: dict[str, WsMessageField] = Field(
        ...,
        description="Message types the client may send.",
    )
    server_to_client: dict[str, WsMessageField] = Field(
        ...,
        description="Message types the server sends.",
    )

    model_config = ConfigDict(populate_by_name=True)
