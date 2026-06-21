'use strict';

const SYMBOLS = {
  white: { king:'♔', queen:'♕', rook:'♖', bishop:'♗', knight:'♘', pawn:'♙' },
  black: { king:'♚', queen:'♛', rook:'♜', bishop:'♝', knight:'♞', pawn:'♟' },
};

// ── State ────────────────────────────────────────────────────────────────────
let ws = null;
let myColor = null;
let myName = 'You';
let currentState = null;
let selectedIdx = null;
let legalMoveTargets = [];   // list of destination indices
let legalMoveObjects = [];   // full move dicts from server
let pendingPromotion = null; // { from, to }

// ── Board DOM ────────────────────────────────────────────────────────────────
function initBoard() {
  const board = document.getElementById('board');
  board.innerHTML = '';

  // Black sees the board rotated 180° — render indices in reverse
  const idxList = myColor === 'black'
    ? Array.from({length: 64}, (_, i) => 63 - i)
    : Array.from({length: 64}, (_, i) => i);

  for (const idx of idxList) {
    const cell = document.createElement('div');
    cell.className = 'cell';
    cell.dataset.idx = idx;
    const row = Math.floor(idx / 8);
    const col = idx % 8;
    cell.classList.add((row + col) % 2 === 0 ? 'light' : 'dark');
    board.appendChild(cell);
  }

  board.addEventListener('click', handleBoardClick);
}

function renderBoard(state) {
  document.querySelectorAll('.cell').forEach(cell => {
    const idx = parseInt(cell.dataset.idx);
    const piece = state.board[idx];
    cell.textContent = piece ? SYMBOLS[piece.color][piece.type] : '';

    // Reset highlight classes, keep base color
    const row = Math.floor(idx / 8);
    const col = idx % 8;
    cell.className = 'cell ' + ((row + col) % 2 === 0 ? 'light' : 'dark');

    if (state.last_move) {
      if (idx === state.last_move.from) cell.classList.add('last-move-from');
      if (idx === state.last_move.to)   cell.classList.add('last-move-to');
    }

    if (state.in_check && piece && piece.type === 'king' && piece.color === state.turn) {
      cell.classList.add('in-check');
    }
  });

  renderHighlights();
}

function renderHighlights() {
  document.querySelectorAll('.cell').forEach(cell => {
    cell.classList.remove('selected', 'legal-move', 'capture-ring');
  });

  if (selectedIdx !== null) {
    const sel = document.querySelector(`.cell[data-idx="${selectedIdx}"]`);
    if (sel) sel.classList.add('selected');
  }

  legalMoveTargets.forEach(toIdx => {
    const cell = document.querySelector(`.cell[data-idx="${toIdx}"]`);
    if (!cell) return;
    if (currentState && currentState.board[toIdx]) {
      cell.classList.add('capture-ring');
    } else {
      cell.classList.add('legal-move');
    }
  });
}

// ── Click handling ───────────────────────────────────────────────────────────
function handleBoardClick(e) {
  if (!currentState || currentState.result) return;
  if (!currentState.both_players_joined) return;

  const cell = e.target.closest('.cell');
  if (!cell) return;
  const idx = parseInt(cell.dataset.idx);

  // Toggle off if clicking already-selected square
  if (idx === selectedIdx) {
    clearSelection();
    return;
  }

  // Execute move if destination is legal
  if (selectedIdx !== null && legalMoveTargets.includes(idx)) {
    const matchingMoves = legalMoveObjects.filter(m => m.to === idx);
    const needsPromotion = matchingMoves.some(m => m.promotion);
    if (needsPromotion) {
      pendingPromotion = { from: selectedIdx, to: idx };
      showPromotionDialog();
    } else {
      sendMove(selectedIdx, idx, null);
      clearSelection();
    }
    return;
  }

  // Select own piece on our turn
  const piece = currentState.board[idx];
  if (piece && piece.color === myColor && myColor === currentState.turn) {
    selectedIdx = idx;
    legalMoveTargets = [];
    legalMoveObjects = [];
    renderHighlights();
    ws.send(JSON.stringify({ type: 'get_legal_moves', idx }));
    return;
  }

  clearSelection();
}

function clearSelection() {
  selectedIdx = null;
  legalMoveTargets = [];
  legalMoveObjects = [];
  renderHighlights();
}

function sendMove(from, to, promotion) {
  ws.send(JSON.stringify({ type: 'make_move', from, to, promotion }));
}

// ── Promotion dialog ─────────────────────────────────────────────────────────
function showPromotionDialog() {
  document.querySelectorAll('.promo-piece').forEach(span => {
    span.textContent = SYMBOLS[myColor][span.dataset.type];
  });
  document.getElementById('promotion-dialog').classList.remove('hidden');
}

document.querySelectorAll('.promo-piece').forEach(span => {
  span.addEventListener('click', e => {
    e.stopPropagation();
    document.getElementById('promotion-dialog').classList.add('hidden');
    if (pendingPromotion) {
      sendMove(pendingPromotion.from, pendingPromotion.to, span.dataset.type);
      clearSelection();
      pendingPromotion = null;
    }
  });
});

// ── Status & overlays ────────────────────────────────────────────────────────
function updateStatus(state) {
  let text = '';
  if (!state.both_players_joined) {
    text = 'Waiting for opponent to join…';
  } else if (state.result === 'checkmate') {
    const winner = capitalize(state.winner);
    text = `${winner} wins by checkmate!`;
  } else if (state.result === 'stalemate') {
    text = "Stalemate — it's a draw!";
  } else if (state.in_check) {
    text = `${capitalize(state.turn)} is in check!`;
  } else if (state.turn === myColor) {
    text = 'Your turn';
  } else {
    text = "Opponent's turn";
  }
  document.getElementById('status').textContent = text;
}

function showGameOver(result, winner) {
  const msg = result === 'checkmate'
    ? (winner === myColor ? '🏆 You win!' : 'You lose.')
    : "Stalemate — it's a draw!";
  document.getElementById('game-over-message').textContent = msg;
  document.getElementById('game-over-overlay').classList.remove('hidden');
}

function capitalize(s) {
  return s ? s.charAt(0).toUpperCase() + s.slice(1) : '';
}

// ── WebSocket ────────────────────────────────────────────────────────────────
function connect(gameId, color) {
  myColor = color;
  const protocol = location.protocol === 'https:' ? 'wss' : 'ws';
  ws = new WebSocket(`${protocol}://${location.host}/ws/${gameId}/${color}`);

  ws.onopen = () => {
    document.getElementById('status').textContent = 'Connected. Waiting for opponent…';
  };

  ws.onmessage = event => {
    const msg = JSON.parse(event.data);

    if (msg.type === 'state') {
      // your_color is only sent on first connection; preserve it thereafter
      if (msg.your_color) myColor = msg.your_color;
      currentState = msg.state;
      renderBoard(currentState);
      updateStatus(currentState);
    } else if (msg.type === 'legal_moves') {
      legalMoveTargets = msg.moves;
      legalMoveObjects = msg.move_objects;
      renderHighlights();
    } else if (msg.type === 'game_over') {
      showGameOver(msg.result, msg.winner);
    } else if (msg.type === 'error') {
      console.warn('Server:', msg.message);
    } else if (msg.type === 'opponent_disconnected') {
      document.getElementById('status').textContent = 'Opponent disconnected.';
    }
  };

  ws.onerror = () => {
    document.getElementById('status').textContent = 'Connection error.';
  };
  ws.onclose = () => {
    if (!currentState?.result) {
      document.getElementById('status').textContent = 'Disconnected.';
    }
  };
}

// ── Lobby ─────────────────────────────────────────────────────────────────────
function showGameUI(gameId, isCreator) {
  document.getElementById('lobby').classList.add('hidden');
  document.getElementById('game-ui').classList.remove('hidden');

  document.getElementById('my-name').textContent = myName;
  document.getElementById('my-color-label').textContent =
    '(' + (myColor === 'white' ? 'White ♔' : 'Black ♚') + ')';

  if (isCreator) {
    document.getElementById('room-code-section').classList.remove('hidden');
    document.getElementById('room-code-display').textContent = gameId;
  }

  initBoard();
}

document.getElementById('create-btn').addEventListener('click', async () => {
  myName = document.getElementById('player-name').value.trim() || 'Player 1';
  try {
    const res = await fetch('/api/games', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({ name: myName }),
    });
    if (!res.ok) throw new Error('Server error');
    const data = await res.json();
    myColor = 'white';
    showGameUI(data.game_id, true);
    connect(data.game_id, 'white');
  } catch (err) {
    alert('Could not create game: ' + err.message);
  }
});

document.getElementById('join-btn').addEventListener('click', async () => {
  const gameId = document.getElementById('room-code-input').value.trim();
  if (!gameId) { alert('Enter a room code.'); return; }
  myName = document.getElementById('player-name').value.trim() || 'Player 2';
  try {
    const res = await fetch(`/api/games/${gameId}/join`, {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({ name: myName }),
    });
    if (res.status === 404) { alert('Game not found. Check the room code.'); return; }
    if (res.status === 409) { alert('Game is already full.'); return; }
    if (!res.ok) throw new Error('Server error');
    myColor = 'black';
    showGameUI(gameId, false);
    connect(gameId, 'black');
  } catch (err) {
    alert('Could not join game: ' + err.message);
  }
});

function resetToLobby() {
  if (ws) { ws.close(); ws = null; }
  myColor = null;
  currentState = null;
  selectedIdx = null;
  legalMoveTargets = [];
  legalMoveObjects = [];
  pendingPromotion = null;

  document.getElementById('game-over-overlay').classList.add('hidden');
  document.getElementById('promotion-dialog').classList.add('hidden');
  document.getElementById('room-code-section').classList.add('hidden');
  document.getElementById('game-ui').classList.add('hidden');
  document.getElementById('lobby').classList.remove('hidden');
  document.getElementById('room-code-input').value = '';
}

document.getElementById('new-game-btn').addEventListener('click', resetToLobby);
document.getElementById('play-again-btn').addEventListener('click', resetToLobby);
