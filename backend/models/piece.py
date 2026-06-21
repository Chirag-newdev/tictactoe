from __future__ import annotations
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .board import Board


class Piece:
    def __init__(self, color: str):
        self.color = color

    def type_name(self) -> str:
        return self.__class__.__name__.lower()

    def pseudolegal_moves(self, board: "Board", idx: int) -> list[dict]:
        raise NotImplementedError


def _sliding_moves(board: "Board", idx: int, color: str, dirs: list) -> list[dict]:
    moves = []
    row, col = divmod(idx, 8)
    for dr, dc in dirs:
        r2, c2 = row + dr, col + dc
        while 0 <= r2 < 8 and 0 <= c2 < 8:
            t_idx = r2 * 8 + c2
            target = board.squares[t_idx]
            if target is None:
                moves.append({"from": idx, "to": t_idx, "promotion": None})
            elif target.color != color:
                moves.append({"from": idx, "to": t_idx, "promotion": None})
                break
            else:
                break
            r2 += dr
            c2 += dc
    return moves


class Pawn(Piece):
    def pseudolegal_moves(self, board: "Board", idx: int) -> list[dict]:
        moves = []
        row, col = divmod(idx, 8)

        if self.color == "white":
            direction, start_row, back_rank = -1, 6, 0
        else:
            direction, start_row, back_rank = 1, 1, 7

        # Single push
        new_row = row + direction
        if 0 <= new_row < 8:
            fwd_idx = new_row * 8 + col
            if board.squares[fwd_idx] is None:
                if new_row == back_rank:
                    for promo in ("queen", "rook", "bishop", "knight"):
                        moves.append({"from": idx, "to": fwd_idx, "promotion": promo})
                else:
                    moves.append({"from": idx, "to": fwd_idx, "promotion": None})
                    # Double push only when single-push square is clear
                    if row == start_row:
                        dbl_row = row + 2 * direction
                        dbl_idx = dbl_row * 8 + col
                        if board.squares[dbl_idx] is None:
                            moves.append({"from": idx, "to": dbl_idx, "promotion": None})

        # Diagonal captures + en passant
        for dc in (-1, 1):
            cap_col = col + dc
            cap_row = row + direction
            if 0 <= cap_row < 8 and 0 <= cap_col < 8:
                cap_idx = cap_row * 8 + cap_col
                target = board.squares[cap_idx]
                if target is not None and target.color != self.color:
                    if cap_row == back_rank:
                        for promo in ("queen", "rook", "bishop", "knight"):
                            moves.append({"from": idx, "to": cap_idx, "promotion": promo})
                    else:
                        moves.append({"from": idx, "to": cap_idx, "promotion": None})
                elif cap_idx == board.en_passant_target:
                    moves.append({
                        "from": idx, "to": cap_idx,
                        "promotion": None, "is_en_passant": True,
                    })

        return moves


class Knight(Piece):
    _OFFSETS = [(-2,-1),(-2,1),(-1,-2),(-1,2),(1,-2),(1,2),(2,-1),(2,1)]

    def pseudolegal_moves(self, board: "Board", idx: int) -> list[dict]:
        moves = []
        row, col = divmod(idx, 8)
        for dr, dc in self._OFFSETS:
            r2, c2 = row + dr, col + dc
            if 0 <= r2 < 8 and 0 <= c2 < 8:
                t_idx = r2 * 8 + c2
                target = board.squares[t_idx]
                if target is None or target.color != self.color:
                    moves.append({"from": idx, "to": t_idx, "promotion": None})
        return moves


class Bishop(Piece):
    _DIRS = [(-1,-1),(-1,1),(1,-1),(1,1)]

    def pseudolegal_moves(self, board: "Board", idx: int) -> list[dict]:
        return _sliding_moves(board, idx, self.color, self._DIRS)


class Rook(Piece):
    _DIRS = [(-1,0),(1,0),(0,-1),(0,1)]

    def pseudolegal_moves(self, board: "Board", idx: int) -> list[dict]:
        return _sliding_moves(board, idx, self.color, self._DIRS)


class Queen(Piece):
    _DIRS = [(-1,-1),(-1,1),(1,-1),(1,1),(-1,0),(1,0),(0,-1),(0,1)]

    def pseudolegal_moves(self, board: "Board", idx: int) -> list[dict]:
        return _sliding_moves(board, idx, self.color, self._DIRS)


class King(Piece):
    _DIRS = [(-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1)]

    def pseudolegal_moves(self, board: "Board", idx: int) -> list[dict]:
        moves = []
        row, col = divmod(idx, 8)
        for dr, dc in self._DIRS:
            r2, c2 = row + dr, col + dc
            if 0 <= r2 < 8 and 0 <= c2 < 8:
                t_idx = r2 * 8 + c2
                target = board.squares[t_idx]
                if target is None or target.color != self.color:
                    moves.append({"from": idx, "to": t_idx, "promotion": None})
        return moves


def make_piece(piece_type: str, color: str) -> Piece:
    return {
        "pawn": Pawn, "knight": Knight, "bishop": Bishop,
        "rook": Rook, "queen": Queen, "king": King,
    }[piece_type](color)
