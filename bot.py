import json
import os
import sys
import urllib.error
import urllib.request

ENV_URL = os.environ.get("MAKEFUN_ENV_URL") or sys.exit("MAKEFUN_ENV_URL is not set")
FILES = "abcdefgh"
SQ_NAMES = [FILES[(i % 4) * 2 + (i // 4) % 2] + str(i // 4 + 1) for i in range(32)]
NAME_TO_SQ = {name: i for i, name in enumerate(SQ_NAMES)}

# Precompute step and jump tables for 32 dark squares
# Directions: 0: (+1,-1), 1: (+1,+1), 2: (-1,-1), 3: (-1,+1)
DIRS = ((1, -1), (1, 1), (-1, -1), (-1, 1))
STEPS = [[-1] * 4 for _ in range(32)]
JUMPS = [[None] * 4 for _ in range(32)]

for s in range(32):
    r, c = s // 4, s % 4
    f = c * 2 + (r & 1)
    for d, (dr, df) in enumerate(DIRS):
        r1, f1 = r + dr, f + df
        if 0 <= r1 < 8 and 0 <= f1 < 8:
            s1 = r1 * 4 + f1 // 2
            STEPS[s][d] = s1
            r2, f2 = r1 + dr, f1 + df
            if 0 <= r2 < 8 and 0 <= f2 < 8:
                s2 = r2 * 4 + f2 // 2
                JUMPS[s][d] = (s1, s2)

# Deterministic Zobrist keys
Z_SEED = 0x9E3779B97F4A7C15
def _next_rand():
    global Z_SEED
    Z_SEED ^= (Z_SEED << 13) & 0xFFFFFFFFFFFFFFFF
    Z_SEED ^= (Z_SEED >> 7)
    Z_SEED ^= (Z_SEED << 17) & 0xFFFFFFFFFFFFFFFF
    return Z_SEED

Z_PIECE = [[_next_rand() for _ in range(32)] for _ in range(4)]  # 0:b, 1:B, 2:w, 3:W
Z_TURN = _next_rand()

# Piece encoding: 0=empty, 1=b, 2=B, 3=w, 4=W
CHAR_TO_P = {".": 0, "b": 1, "B": 2, "w": 3, "W": 4}

# Center/PST bonuses for 32 squares
PST_MAN_B = [
    4, 6, 6, 4,
    2, 4, 4, 2,
    4, 8, 8, 4,
    6, 12, 12, 6,
    8, 14, 14, 8,
    12, 16, 16, 12,
    18, 20, 20, 18,
    0, 0, 0, 0,
]
PST_MAN_W = PST_MAN_B[::-1]
PST_KING = [
    0, 2, 2, 0,
    2, 6, 6, 4,
    4, 10, 10, 4,
    6, 14, 14, 6,
    6, 14, 14, 6,
    4, 10, 10, 4,
    4, 6, 6, 2,
    0, 2, 2, 0,
]

def post(path, body):
    req = urllib.request.Request(
        ENV_URL + path,
        data=json.dumps(body).encode(),
        headers={"content-type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req) as res:
            return json.load(res)
    except urllib.error.HTTPError as e:
        sys.exit(f"{path}: HTTP {e.code} {e.read().decode(errors='replace')}")

def parse_pos(pos_str):
    parts = pos_str.split()
    board = [CHAR_TO_P[c] for c in parts[0]]
    turn = 1 if parts[1] == "b" else -1
    no_cap = int(parts[2])
    return board, turn, no_cap

def gen_moves(board, turn):
    # Returns (moves_list, is_capture)
    # Each move is (path_tuple, captured_tuple, crowns_bool)
    caps = []
    if turn == 1:
        man, king, opp1, opp2 = 1, 2, 3, 4
        man_dirs = (0, 1)
        king_dirs = (0, 1, 2, 3)
        promo_rank = 7
    else:
        man, king, opp1, opp2 = 3, 4, 1, 2
        man_dirs = (2, 3)
        king_dirs = (0, 1, 2, 3)
        promo_rank = 0

    def dfs_cap(sq, is_king, path, jumped):
        dirs = king_dirs if is_king else man_dirs
        found = False
        for d in dirs:
            j = JUMPS[sq][d]
            if j is not None:
                mid, dst = j
                if (board[mid] == opp1 or board[mid] == opp2) and board[dst] == 0:
                    if mid not in jumped:
                        found = True
                        jumped.append(mid)
                        path.append(dst)
                        if not is_king and (dst // 4) == promo_rank:
                            # Crowning ends the move
                            caps.append((tuple(path), tuple(jumped), True))
                        else:
                            dfs_cap(dst, is_king, path, jumped)
                        path.pop()
                        jumped.pop()
        if not found and len(jumped) > 0:
            caps.append((tuple(path), tuple(jumped), False))

    for s in range(32):
        p = board[s]
        if p == man or p == king:
            is_k = (p == king)
            dfs_cap(s, is_k, [s], [])

    if caps:
        return caps, True

    steps = []
    for s in range(32):
        p = board[s]
        if p == man or p == king:
            is_k = (p == king)
            dirs = king_dirs if is_k else man_dirs
            for d in dirs:
                dst = STEPS[s][d]
                if dst != -1 and board[dst] == 0:
                    crowns = (not is_k) and ((dst // 4) == promo_rank)
                    steps.append(((s, dst), (), crowns))
    return steps, False

def evaluate(board, turn):
    score = 0
    b_cnt = 0
    w_cnt = 0
    for s in range(32):
        p = board[s]
        if p == 0:
            continue
        if p == 1:
            score += 100 + PST_MAN_B[s]
            b_cnt += 1
        elif p == 2:
            score += 165 + PST_KING[s]
            b_cnt += 1
        elif p == 3:
            score -= 100 + PST_MAN_W[s]
            w_cnt += 1
        else:
            score -= 165 + PST_KING[s]
            w_cnt += 1
    if b_cnt == 0:
        return -99999 if turn == 1 else 99999
    if w_cnt == 0:
        return 99999 if turn == 1 else -99999
    # Trade-down bonus when ahead
    total = b_cnt + w_cnt
    if score > 50:
        score += (24 - total) * 2
    elif score < -50:
        score -= (24 - total) * 2
    return score if turn == 1 else -score

def compute_hash(board, turn):
    h = Z_TURN if turn == 1 else 0
    for s in range(32):
        p = board[s]
        if p:
            h ^= Z_PIECE[p - 1][s]
    return h

class SearchTimeout(Exception):
    pass

def search_best(board, turn, no_cap, legal_strs):
    if len(legal_strs) == 1:
        return legal_strs[0]

    board = list(board)
    tt = {}
    killers = [[None, None] for _ in range(64)]
    history = {}
    nodes = 0
    max_nodes = 35000
    h0 = compute_hash(board, turn)

    def make_move(mv, h, p_turn):
        path, jumped, crowns = mv
        src, dst = path[0], path[-1]
        piece = board[src]
        board[src] = 0
        h ^= Z_PIECE[piece - 1][src]
        new_piece = (piece + 1) if crowns else piece
        board[dst] = new_piece
        h ^= Z_PIECE[new_piece - 1][dst]
        cap_pieces = []
        for mid in jumped:
            cp = board[mid]
            cap_pieces.append((mid, cp))
            board[mid] = 0
            h ^= Z_PIECE[cp - 1][mid]
        h ^= Z_TURN
        return piece, cap_pieces, h

    def unmake_move(mv, piece, cap_pieces):
        path, _, _ = mv
        src, dst = path[0], path[-1]
        board[dst] = 0
        board[src] = piece
        for mid, cp in cap_pieces:
            board[mid] = cp

    def qsearch(alpha, beta, p_turn, ply, nc, h):
        nonlocal nodes
        nodes += 1
        if nodes >= max_nodes:
            raise SearchTimeout()
        if nc >= 40:
            return 0
        moves, is_cap = gen_moves(board, p_turn)
        if not moves:
            return -100000 + ply
        if not is_cap:
            return evaluate(board, p_turn)
        moves.sort(key=lambda m: (len(m[1]), m[2]), reverse=True)
        best = -1000000
        for mv in moves:
            piece, caps, nh = make_move(mv, h, p_turn)
            val = -qsearch(-beta, -alpha, -p_turn, ply + 1, 0, nh)
            unmake_move(mv, piece, caps)
            if val > best:
                best = val
            if val > alpha:
                alpha = val
                if alpha >= beta:
                    break
        return best

    def alphabeta(depth, alpha, beta, p_turn, ply, nc, h):
        nonlocal nodes
        nodes += 1
        if nodes >= max_nodes:
            raise SearchTimeout()
        if nc >= 40:
            return 0, None

        orig_alpha = alpha
        tt_entry = tt.get(h)
        tt_move = None
        if tt_entry is not None:
            t_depth, t_flag, t_val, t_mv = tt_entry
            tt_move = t_mv
            if t_depth >= depth:
                if t_flag == 0:
                    return t_val, t_mv
                elif t_flag == 1 and t_val > alpha:
                    alpha = t_val
                elif t_flag == 2 and t_val < beta:
                    beta = t_val
                if alpha >= beta:
                    return t_val, t_mv

        if depth <= 0:
            return qsearch(alpha, beta, p_turn, ply, nc, h), None

        moves, is_cap = gen_moves(board, p_turn)
        if not moves:
            return -100000 + ply, None

        if len(moves) == 1 and ply > 0:
            mv = moves[0]
            piece, caps, nh = make_move(mv, h, p_turn)
            n_nc = 0 if is_cap else nc + 1
            val, _ = alphabeta(depth - 1, -beta, -alpha, -p_turn, ply + 1, n_nc, nh)
            unmake_move(mv, piece, caps)
            return -val, mv

        k1, k2 = killers[ply] if ply < 64 else (None, None)
        def move_key(m):
            if m == tt_move:
                return (4, 0)
            if is_cap:
                return (3, len(m[1]) * 2 + (1 if m[2] else 0))
            if m[2]:
                return (2, 0)
            if m == k1:
                return (1, 2)
            if m == k2:
                return (1, 1)
            return (0, history.get((m[0][0], m[0][-1]), 0))

        moves.sort(key=move_key, reverse=True)
        best_val = -1000000
        best_mv = moves[0]
        n_nc = 0 if is_cap else nc + 1

        for mv in moves:
            piece, caps, nh = make_move(mv, h, p_turn)
            val, _ = alphabeta(depth - 1, -beta, -alpha, -p_turn, ply + 1, n_nc, nh)
            val = -val
            unmake_move(mv, piece, caps)
            if val > best_val:
                best_val = val
                best_mv = mv
            if val > alpha:
                alpha = val
                if alpha >= beta:
                    if not is_cap and ply < 64:
                        if killers[ply][0] != mv:
                            killers[ply][1] = killers[ply][0]
                            killers[ply][0] = mv
                        key = (mv[0][0], mv[0][-1])
                        history[key] = history.get(key, 0) + depth * depth
                    break

        flag = 0 if orig_alpha < best_val < beta else (1 if best_val >= beta else 2)
        if len(tt) > 100000:
            tt.clear()
        tt[h] = (depth, flag, best_val, best_mv)
        return best_val, best_mv

    best_move = None
    for d in range(1, 20):
        try:
            _, mv = alphabeta(d, -200000, 200000, turn, 0, no_cap, h0)
            if mv is not None:
                best_move = mv
        except SearchTimeout:
            break

    if best_move is not None:
        mv_str = "".join(SQ_NAMES[sq] for sq in best_move[0])
        if mv_str in legal_strs:
            return mv_str
    return legal_strs[0]

def main():
    while True:
        g = post("/game", {})
        if g["status"] == "done":
            break
        while g["status"] == "your_move":
            board, turn, no_cap = parse_pos(g["position"])
            mv = search_best(board, turn, no_cap, g["legal_moves"])
            g = post("/move", {"game": g["game"], "move": mv})
        print(f"game {g['game']}: {g['outcome']} by {g['reason']}", file=sys.stderr)
    print(f"done: {g.get('wins')} won, {g.get('draws')} drawn, {g.get('losses')} lost", file=sys.stderr)

if __name__ == "__main__":
    main()
