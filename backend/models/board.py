from __future__ import annotations
from .piece import Piece, Pawn, Knight, Bishop, Rook, Queen, King, make_piece


class Board:
    def __init__(self):
        self.squares: list[Piece | None] = [None] * 64
        self.castling_rights: dict[str, bool] = {
            "wK": True, "wQ": True, "bK": True, "bQ": True
        }
        self.en_passant_target: int | None = None
        self.king_pos: dict[str, int] = {"white": 60, "black": 4}

    def setup_initial_position(self) -> None:
        order = [Rook, Knight, Bishop, Queen, King, Bishop, Knight, Rook]
        for col, cls in enumerate(order):
            self.squares[col] = cls("black")
            self.squares[56 + col] = cls("white")
        for col in range(8):
            self.squares[8 + col] = Pawn("black")
            self.squares[48 + col] = Pawn("white")
        self.king_pos = {"white": 60, "black": 4}
        self.castling_rights = {"wK": True, "wQ": True, "bK": True, "bQ": True}
        self.en_passant_target = None

    def clone(self) -> "Board":
        b = Board.__new__(Board)
        b.squares = list(self.squares)
        b.castling_rights = self.castling_rights.copy()
        b.en_passant_target = self.en_passant_target
        b.king_pos = self.king_pos.copy()
        return b

    def is_square_attacked_by(self, idx: int, attacker_color: str) -> bool:
        row, col = divmod(idx, 8)

        # Pawn attacks (reverse-cast from target)
        if attacker_color == "white":
            for p_idx in (idx + 7, idx + 9):
                if 0 <= p_idx < 64:
                    p_row, p_col = divmod(p_idx, 8)
                    if p_row == row + 1 and abs(p_col - col) == 1:
                        p = self.squares[p_idx]
                        if isinstance(p, Pawn) and p.color == "white":
                            return True
        else:
            for p_idx in (idx - 7, idx - 9):
                if 0 <= p_idx < 64:
                    p_row, p_col = divmod(p_idx, 8)
                    if p_row == row - 1 and abs(p_col - col) == 1:
                        p = self.squares[p_idx]
                        if isinstance(p, Pawn) and p.color == "black":
                            return True

        # Knight attacks
        for dr, dc in ((-2,-1),(-2,1),(-1,-2),(-1,2),(1,-2),(1,2),(2,-1),(2,1)):
            r2, c2 = row + dr, col + dc
            if 0 <= r2 < 8 and 0 <= c2 < 8:
                p = self.squares[r2 * 8 + c2]
                if isinstance(p, Knight) and p.color == attacker_color:
                    return True

        # King attacks (prevents kings from moving adjacent to each other)
        for dr, dc in ((-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1)):
            r2, c2 = row + dr, col + dc
            if 0 <= r2 < 8 and 0 <= c2 < 8:
                p = self.squares[r2 * 8 + c2]
                if isinstance(p, King) and p.color == attacker_color:
                    return True

        # Bishop / Queen diagonal rays
        for dr, dc in ((-1,-1),(-1,1),(1,-1),(1,1)):
            r2, c2 = row + dr, col + dc
            while 0 <= r2 < 8 and 0 <= c2 < 8:
                p = self.squares[r2 * 8 + c2]
                if p is not None:
                    if p.color == attacker_color and isinstance(p, (Bishop, Queen)):
                        return True
                    break
                r2 += dr
                c2 += dc

        # Rook / Queen straight rays
        for dr, dc in ((-1,0),(1,0),(0,-1),(0,1)):
            r2, c2 = row + dr, col + dc
            while 0 <= r2 < 8 and 0 <= c2 < 8:
                p = self.squares[r2 * 8 + c2]
                if p is not None:
                    if p.color == attacker_color and isinstance(p, (Rook, Queen)):
                        return True
                    break
                r2 += dr
                c2 += dc

        return False

    def is_in_check(self, color: str) -> bool:
        opponent = "black" if color == "white" else "white"
        return self.is_square_attacked_by(self.king_pos[color], opponent)

    def get_castling_moves(self, color: str) -> list[dict]:
        moves = []
        opponent = "black" if color == "white" else "white"

        if color == "white":
            # Kingside: e1(60)→g1(62), rook h1(63)→f1(61)
            if self.castling_rights["wK"]:
                if self.squares[61] is None and self.squares[62] is None:
                    if not any(self.is_square_attacked_by(s, opponent) for s in (60, 61, 62)):
                        moves.append({"from": 60, "to": 62, "promotion": None, "is_castle": "kingside"})
            # Queenside: e1(60)→c1(58), rook a1(56)→d1(59)
            if self.castling_rights["wQ"]:
                if all(self.squares[s] is None for s in (57, 58, 59)):
                    if not any(self.is_square_attacked_by(s, opponent) for s in (58, 59, 60)):
                        moves.append({"from": 60, "to": 58, "promotion": None, "is_castle": "queenside"})
        else:
            # Kingside: e8(4)→g8(6), rook h8(7)→f8(5)
            if self.castling_rights["bK"]:
                if self.squares[5] is None and self.squares[6] is None:
                    if not any(self.is_square_attacked_by(s, opponent) for s in (4, 5, 6)):
                        moves.append({"from": 4, "to": 6, "promotion": None, "is_castle": "kingside"})
            # Queenside: e8(4)→c8(2), rook a8(0)→d8(3)
            if self.castling_rights["bQ"]:
                if all(self.squares[s] is None for s in (1, 2, 3)):
                    if not any(self.is_square_attacked_by(s, opponent) for s in (2, 3, 4)):
                        moves.append({"from": 4, "to": 2, "promotion": None, "is_castle": "queenside"})

        return moves

    def get_legal_moves(self, idx: int) -> list[dict]:
        piece = self.squares[idx]
        if piece is None:
            return []
        pseudolegal = piece.pseudolegal_moves(self, idx)
        if isinstance(piece, King):
            pseudolegal += self.get_castling_moves(piece.color)
        legal = []
        for move in pseudolegal:
            clone = self.clone()
            clone.apply_move(move)
            if not clone.is_in_check(piece.color):
                legal.append(move)
        return legal

    def get_all_legal_moves(self, color: str) -> list[dict]:
        moves = []
        for idx in range(64):
            p = self.squares[idx]
            if p is not None and p.color == color:
                moves.extend(self.get_legal_moves(idx))
        return moves

    def apply_move(self, move: dict) -> None:
        from_idx = move["from"]
        to_idx = move["to"]
        piece = self.squares[from_idx]

        # En passant target is consumed on every move
        self.en_passant_target = None

        # En passant capture: remove the pawn that sits beside the capturing pawn
        if move.get("is_en_passant"):
            # Captured pawn is one rank behind the landing square in the direction we came from
            cap_idx = to_idx + 8 if piece.color == "white" else to_idx - 8
            self.squares[cap_idx] = None

        # Castling: move the rook alongside the king
        if move.get("is_castle"):
            if move["is_castle"] == "kingside":
                if piece.color == "white":
                    self.squares[61], self.squares[63] = self.squares[63], None
                else:
                    self.squares[5], self.squares[7] = self.squares[7], None
            else:
                if piece.color == "white":
                    self.squares[59], self.squares[56] = self.squares[56], None
                else:
                    self.squares[3], self.squares[0] = self.squares[0], None

        # Promotion: swap pawn for chosen piece
        if move.get("promotion"):
            piece = make_piece(move["promotion"], piece.color)

        # Place piece at destination
        self.squares[to_idx] = piece
        self.squares[from_idx] = None

        if isinstance(piece, King):
            self.king_pos[piece.color] = to_idx

        # Revoke castling rights on king or rook move
        if isinstance(piece, King):
            if piece.color == "white":
                self.castling_rights["wK"] = self.castling_rights["wQ"] = False
            else:
                self.castling_rights["bK"] = self.castling_rights["bQ"] = False
        elif isinstance(piece, Rook):
            _ROOK_RIGHTS = {56: "wQ", 63: "wK", 0: "bQ", 7: "bK"}
            if from_idx in _ROOK_RIGHTS:
                self.castling_rights[_ROOK_RIGHTS[from_idx]] = False

        # Revoke rights if a rook is captured
        _ROOK_RIGHTS = {56: "wQ", 63: "wK", 0: "bQ", 7: "bK"}
        if to_idx in _ROOK_RIGHTS:
            self.castling_rights[_ROOK_RIGHTS[to_idx]] = False

        # Set en passant target for double pawn push (skipped square)
        if isinstance(piece, Pawn) and abs(to_idx - from_idx) == 16:
            self.en_passant_target = (from_idx + to_idx) // 2

    def to_dict(self) -> dict:
        return {
            "squares": [
                {"type": p.type_name(), "color": p.color} if p else None
                for p in self.squares
            ],
            "castling_rights": self.castling_rights,
            "en_passant_target": self.en_passant_target,
        }
