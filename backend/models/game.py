from .board import Board
from .player import Player


class Game:
    def __init__(self, game_id: str):
        self.game_id = game_id
        self.board = Board()
        self.board.setup_initial_position()
        self.players: dict[str, Player] = {}
        self.turn = "white"
        self.result: str | None = None
        self.winner: str | None = None
        self.move_history: list[dict] = []

    def add_player(self, player: Player) -> bool:
        if player.color in self.players:
            return False
        self.players[player.color] = player
        return True

    def is_full(self) -> bool:
        return len(self.players) == 2

    def get_result(self) -> str:
        moves = self.board.get_all_legal_moves(self.turn)
        if moves:
            return "playing"
        return "checkmate" if self.board.is_in_check(self.turn) else "stalemate"

    def make_move(self, color: str, move: dict) -> dict:
        if self.result:
            return {"error": "Game is over"}
        if color != self.turn:
            return {"error": "Not your turn"}
        if not (0 <= move.get("from", -1) < 64 and 0 <= move.get("to", -1) < 64):
            return {"error": "Invalid square indices"}

        piece = self.board.squares[move["from"]]
        if piece is None or piece.color != color:
            return {"error": "No friendly piece at source square"}

        legal = self.board.get_legal_moves(move["from"])
        move_match = next(
            (m for m in legal
             if m["to"] == move["to"] and m.get("promotion") == move.get("promotion")),
            None,
        )
        if not move_match:
            return {"error": "Illegal move"}

        self.board.apply_move(move_match)
        self.move_history.append(move_match)
        self.turn = "black" if self.turn == "white" else "white"

        result = self.get_result()
        if result != "playing":
            self.result = result
            if result == "checkmate":
                self.winner = "black" if self.turn == "white" else "white"

        return {"ok": True}

    def to_state_dict(self) -> dict:
        board_data = self.board.to_dict()
        return {
            "board": board_data["squares"],
            "turn": self.turn,
            "castling_rights": board_data["castling_rights"],
            "en_passant_target": board_data["en_passant_target"],
            "result": self.result,
            "winner": self.winner,
            "in_check": self.board.is_in_check(self.turn) if not self.result else False,
            "last_move": self.move_history[-1] if self.move_history else None,
            "both_players_joined": len(self.players) == 2,
        }
