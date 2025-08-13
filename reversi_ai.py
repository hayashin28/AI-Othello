
# reversi_ai.py  — 授業あんちょこ版（AIフルパック）
# =============================================================================
# 🧾 一枚で分かるAIたち（授業での呼び名）
#   RandomAI       : サイコロAI（合法手からランダム）
#   GreedyFlipAI   : たくさん返すAI（返り枚数最大）
#   MobilityAI     : 動きやすさAI（可動力 = 手数差 重視）
#   HeuristicAI    : 位置点＋可動力ペナルティ（軽量で優等生）
#   NegamaxAI      : 読むAI（αβ枝刈り付きのミニマックス）
#   RLLinearAgent  : ハイブリッド学習AI（序=定石/中=RL/終=読む）
#   MCTSAgent      : たくさん試すAI（軽量MCTS）
#
# 🧠 RLの超要点：
#   V(s) ≒ w·φ(s)（線形近似）
#   φ(s) は8次元（バイアス, 石差, 手数差, 角/辺/フロンティア, 位置評価差, 空き率）
#   学習は対局終了時に w ← w + α * (報酬 - 予測) * φ
# =============================================================================
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional, Tuple, List, Dict
import json, random, math
from pathlib import Path

from reversi_core import ReversiBoard, EMPTY, BLACK, WHITE, DIRECTIONS

# --- 位置評価テーブル（角◎, 危険マス△を軽く反映） --------------------------
EVAL = [
    [120,-25, 10,  5,  5, 10,-25,120],
    [-25,-30,  1,  1,  1,  1,-30,-25],
    [ 10,  1,  5,  2,  2,  5,  1, 10],
    [  5,  1,  2,  1,  1,  2,  1,  5],
    [  5,  1,  2,  1,  1,  2,  1,  5],
    [ 10,  1,  5,  2,  2,  5,  1, 10],
    [-25,-30,  1,  1,  1,  1,-30,-25],
    [120,-25, 10,  5,  5, 10,-25,120],
]

def _apply_on_copy(board: ReversiBoard, r:int, c:int, color:int) -> ReversiBoard:
    """コピーに一手打って返す：探索/評価/ロールアウトの基本テク"""
    nb = board.copy()
    nb.apply_move(r,c,color)
    return nb

# --- 共通インターフェース ----------------------------------------------------
class Agent:
    def choose_move(self, board: ReversiBoard, color:int) -> Optional[Tuple[int,int]]:
        """一手を返す（無ければ None）"""
        raise NotImplementedError
    def on_game_end(self, reward: float) -> None:
        """終了時フック（学習系のみ使う）"""
        pass

# --- 1) サイコロAI -----------------------------------------------------------
@dataclass
class RandomAI(Agent):
    def choose_move(self, board: ReversiBoard, color:int) -> Optional[Tuple[int,int]]:
        moves = board.list_valid_moves(color)
        return random.choice(moves) if moves else None

# --- 2) たくさん返すAI -------------------------------------------------------
@dataclass
class GreedyFlipAI(Agent):
    def choose_move(self, board: ReversiBoard, color:int) -> Optional[Tuple[int,int]]:  # 返り枚数が最大の手
        moves = board.list_valid_moves(color)
        if not moves: return None
        best, best_cnt = None, -1
        b0,w0 = board.score(); base = b0 if color==BLACK else w0
        for r,c in moves:
            nb = _apply_on_copy(board, r,c,color)
            b,w = nb.score(); cur = b if color==BLACK else w
            flipped = cur - base - 1  # 置いた1枚は除く
            if flipped > best_cnt: best_cnt, best = flipped, (r,c)
        return best

# --- 3) 動きやすさAI ---------------------------------------------------------
@dataclass
class MobilityAI(Agent):
    def choose_move(self, board: ReversiBoard, color:int) -> Optional[Tuple[int,int]]:
        opp = BLACK if color == WHITE else WHITE
        moves = board.list_valid_moves(color)
        if not moves: return None
        best, best_sc = None, -1e18
        for r,c in moves:
            nb = _apply_on_copy(board, r,c,color)
            sc = len(nb.list_valid_moves(color)) - len(nb.list_valid_moves(opp))
            if sc > best_sc: best_sc, best = sc, (r,c)
        return best

# --- 4) 位置評価ヒューリスティック -------------------------------------------
@dataclass
class HeuristicAI(Agent):
    noise: float = 0.25  # ちょいランダムで単調回避
    def choose_move(self, board: ReversiBoard, color:int) -> Optional[Tuple[int,int]]:
        moves = board.list_valid_moves(color)
        if not moves: return None
        opp = BLACK if color == WHITE else WHITE
        best, best_score = None, -1e18
        for r,c in moves:
            nb = _apply_on_copy(board, r,c,color)
            mobility_penalty = len(nb.list_valid_moves(opp)) * 1.2
            pos_base = EVAL[r][c]
            my_eval = 0; op_eval = 0
            for rr in range(8):
                for cc in range(8):
                    if nb.grid[rr][cc]==color: my_eval += EVAL[rr][cc]
                    elif nb.grid[rr][cc]==opp: op_eval += EVAL[rr][cc]
            score = pos_base + (my_eval - op_eval)*0.1 - mobility_penalty + random.uniform(-self.noise, self.noise)
            if score > best_score: best_score, best = score, (r,c)
        return best

# --- 共有ユーティリティ：空き数/静的評価/αβ -----------------------------------
def _count_empties(board: ReversiBoard) -> int:
    return sum(1 for r in range(8) for c in range(8) if board.grid[r][c]==EMPTY)

def _eval_static(board: ReversiBoard, color:int) -> float:
    """非終局の軽量評価：位置評価差 + 可動力差*3 + 石差*2（色視点）"""
    opp = BLACK if color == WHITE else WHITE
    b,w = board.score(); disc = (b-w) if color==BLACK else (w-b)
    my_eval = 0; op_eval = 0
    for r in range(8):
        for c in range(8):
            if board.grid[r][c]==color: my_eval += EVAL[r][c]
            elif board.grid[r][c]==opp: op_eval += EVAL[r][c]
    mobility = len(board.list_valid_moves(color)) - len(board.list_valid_moves(opp))
    return my_eval - op_eval + mobility*3 + disc*2

def _negamax(board: ReversiBoard, color:int, depth:int, alpha:float, beta:float) -> float:
    """Negamax（αβ枝刈り）。終局=石差*1000で勝ちを絶対優先"""
    opp = BLACK if color == WHITE else WHITE
    if board.game_over():
        b,w = board.score()
        final = (b-w) if color==BLACK else (w-b)
        return final * 1000
    if depth == 0:
        return _eval_static(board, color)

    moves = board.list_valid_moves(color)
    if not moves:
        return -_negamax(board, opp, depth, -beta, -alpha)  # パス

    # 角優先 → 位置点順で展開（手順前後）
    def key(mv):
        r,c = mv; corner = 1 if (r,c) in [(0,0),(0,7),(7,0),(7,7)] else 0
        return (corner, EVAL[r][c])
    moves.sort(key=key, reverse=True)

    best = -1e18
    for r,c in moves:
        nb = _apply_on_copy(board, r,c,color)
        val = -_negamax(nb, opp, depth-1, -beta, -alpha)
        if val > best: best = val
        if best > alpha: alpha = best
        if alpha >= beta: break
    return best

# --- 5) 読むAI（Negamax） ----------------------------------------------------
@dataclass
class NegamaxAI(Agent):
    depth: int = 6
    solve_threshold_empties: int = 10  # 空きが少ない時は+2深く読む
    def choose_move(self, board: ReversiBoard, color:int) -> Optional[Tuple[int,int]]:
        empties = _count_empties(board)
        d = self.depth + (2 if empties <= self.solve_threshold_empties else 0)
        moves = board.list_valid_moves(color)
        if not moves: return None
        best, best_val = None, -1e18
        opp = BLACK if color == WHITE else WHITE
        for r,c in moves:
            nb = _apply_on_copy(board, r,c,color)
            val = -_negamax(nb, opp, d-1, -1e18, 1e18)
            if val > best_val: best_val, best = val, (r,c)
        return best

# --- 6) 学習AI（線形近似×ハイブリッド） --------------------------------------
FEATURE_DIM = 8  # 覚える：バイアス込みで8要素（試験に出る）

def _features(board: ReversiBoard, ai_color:int) -> List[float]:
    """φ(s) の作り方（丸暗記ポイント）"""
    opp = BLACK if ai_color == WHITE else WHITE
    feats: List[float] = [1.0]  # (1) バイアス
    b,w = board.score(); diff = (b-w) if ai_color==BLACK else (w-b)
    feats.append(diff/64.0)     # (2) 石差/64
    my_m = len(board.list_valid_moves(ai_color))
    op_m = len(board.list_valid_moves(opp))
    feats.append((my_m - op_m)/max(1,my_m+op_m))  # (3) 手数差/合計
    corners = [(0,0),(0,7),(7,0),(7,7)]
    my_c = sum(1 for r,c in corners if board.grid[r][c]==ai_color)
    op_c = sum(1 for r,c in corners if board.grid[r][c]==opp)
    feats.append((my_c - op_c)/4.0)  # (4) 角差/4
    edge_cells = list(set([(0,c) for c in range(8)] + [(7,c) for c in range(8)] + [(r,0) for r in range(8)] + [(r,7) for r in range(8)]))
    my_e = sum(1 for r,c in edge_cells if board.grid[r][c]==ai_color)
    op_e = sum(1 for r,c in edge_cells if board.grid[r][c]==opp)
    feats.append((my_e - op_e)/24.0) # (5) 辺差/24
    def frontier_count(color:int)->int:
        cnt=0
        for r in range(8):
            for c in range(8):
                if board.grid[r][c]==color:
                    for dr,dc in DIRECTIONS:
                        rr,cc = r+dr,c+dc
                        if 0<=rr<8 and 0<=cc<8 and board.grid[rr][cc]==EMPTY:
                            cnt+=1; break
        return cnt
    my_f = frontier_count(ai_color); op_f = frontier_count(opp)
    feats.append((op_f - my_f)/32.0) # (6) フロンティア（相手-自分）/32
    my_eval = 0; op_eval = 0
    for r in range(8):
        for c in range(8):
            if board.grid[r][c]==ai_color: my_eval += EVAL[r][c]
            elif board.grid[r][c]==opp:   op_eval += EVAL[r][c]
    feats.append((my_eval - op_eval)/200.0)  # (7) 位置評価差/200
    feats.append(_count_empties(board)/64.0) # (8) 空き率
    if len(feats) < FEATURE_DIM: feats += [0.0]*(FEATURE_DIM-len(feats))
    elif len(feats) > FEATURE_DIM: feats = feats[:FEATURE_DIM]
    return feats

def _dot(a:List[float], b:List[float])->float:
    return sum(x*y for x,y in zip(a,b))

OPEN_PREFS = {  # 序盤は中央4方向の“定石っぽい”手から
    BLACK: [(2,3),(3,2),(4,5),(5,4)],
    WHITE: [(2,4),(3,5),(4,2),(5,3)],
}
def _opening_move(board: ReversiBoard, color:int) -> Optional[Tuple[int,int]]:
    legal = set(board.list_valid_moves(color))
    for mv in OPEN_PREFS[color]:
        if mv in legal: return mv
    return None

@dataclass
class RLLinearAgent(Agent):
    # 学習ハイパラ（授業では α=学習率, ε=探索率 と呼ぶ）
    alpha: float = 0.04
    epsilon: float = 0.08
    learn_color: int = BLACK
    weights_path: Path = field(default_factory=lambda: Path(__file__).with_name("rl_weights.json"))
    w: List[float] = field(default_factory=lambda: [0.0]*FEATURE_DIM)
    _traj: List[List[float]] = field(default_factory=list)

    # 自動切替のしきい値（授業で“序中終のスイッチ”と説明）
    use_opening_book: bool = True
    opening_ply: int = 8
    use_endgame_search: bool = True
    endgame_empties_threshold: int = 16
    endgame_depth_max: int = 8

    # --- 重みの保存/読み込み（JSON） -----------------------------------------
    def load(self) -> None:
        try:
            if self.weights_path.exists():
                data = json.loads(self.weights_path.read_text(encoding="utf-8"))
                w = list(map(float, data.get("w", [])))
                if len(w) < FEATURE_DIM: w += [0.0]*(FEATURE_DIM-len(w))
                elif len(w) > FEATURE_DIM: w = w[:FEATURE_DIM]
                self.w = w
                self.alpha = float(data.get("alpha", self.alpha))
                self.epsilon = float(data.get("epsilon", self.epsilon))
        except Exception as e:
            print("RLLinearAgent.load error:", e)

    def save(self) -> None:
        try:
            payload = {"w": self.w, "alpha": self.alpha, "epsilon": self.epsilon, "feature_dim": FEATURE_DIM}
            self.weights_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as e:
            print("RLLinearAgent.save error:", e)

    def reset_weights(self) -> None:
        self.w = [0.0]*FEATURE_DIM
        self._traj.clear()
        self.save()

    # --- 中盤RL（ε-greedy） ---------------------------------------------------
    def _value(self, feats: List[float]) -> float:
        return _dot(self.w, feats)

    def _rl_choose(self, board: ReversiBoard, color:int) -> Optional[Tuple[int,int]]:
        moves = board.list_valid_moves(color)
        if not moves: return None
        if random.random() < self.epsilon:   # 探索（ランダム寄りに1手）
            r,c = random.choice(moves)
            ns = _apply_on_copy(board, r,c,color)
            if color == self.learn_color: self._traj.append(_features(ns, color))
            return (r,c)
        # 活用（w·φ 最大の手）
        best = None; best_val = -1e18; best_feats = None
        for r,c in moves:
            ns = _apply_on_copy(board, r,c,color)
            f = _features(ns, color)
            v = self._value(f)
            if v > best_val: best_val, best, best_feats = v, (r,c), f
        if color == self.learn_color and best_feats is not None: self._traj.append(best_feats)
        return best

    # --- 序中終の自動切替 -----------------------------------------------------
    def choose_move(self, board: ReversiBoard, color:int) -> Optional[Tuple[int,int]]:
        empties = _count_empties(board)
        ply = 60 - empties  # 64-empties-4（初期4石）= 60-empties

        # 序盤：定石ぽい手を優先（局面の形を安定化して学習効率↑）
        if self.use_opening_book and ply < self.opening_ply:
            mv = _opening_move(board, color)
            if mv is not None: return mv

        # 終盤：読むAIに切替（Negamax）※空きが少ないほど深く
        if self.use_endgame_search and empties <= self.endgame_empties_threshold:
            if   empties <= 2:  depth = min(self.endgame_depth_max, 18)
            elif empties <= 4:  depth = min(self.endgame_depth_max, 16)
            elif empties <= 6:  depth = min(self.endgame_depth_max, 14)
            elif empties <= 8:  depth = min(self.endgame_depth_max, 12)
            elif empties <= 10: depth = min(self.endgame_depth_max, 10)
            elif empties <= 12: depth = min(self.endgame_depth_max, 8)
            elif empties <= 16: depth = min(self.endgame_depth_max, 6)
            else:               depth = min(self.endgame_depth_max, 4)
            moves = board.list_valid_moves(color)
            if not moves: return None
            best, best_val = None, -1e18
            opp = BLACK if color == WHITE else WHITE
            for r,c in moves:
                nb = _apply_on_copy(board, r,c,color)
                val = -_negamax(nb, opp, depth-1, -1e18, 1e18)
                if val > best_val: best_val, best = val, (r,c)
            return best

        # 中盤：ふつうにRLで選ぶ
        return self._rl_choose(board, color)

    # --- 終局時学習（丸暗記式） ----------------------------------------------
    def on_game_end(self, reward: float) -> None:
        # for すべてのφ:  w_i ← w_i + α * (R - w·φ) * φ_i
        if not self._traj: return
        for f in self._traj:
            pred = self._value(f)
            err = (reward - pred)
            n = min(len(self.w), len(f))
            for i in range(n):
                self.w[i] += self.alpha * err * f[i]
        self._traj.clear()
        self.save()

# --- 7) たくさん試すAI（MCTS） -----------------------------------------------
@dataclass
class MCTSAgent(Agent):
    iterations: int = 300                   # たくさん回すほど精度↑（時間は増える）
    c_uct: float = math.sqrt(2.0)          # UCBの定数（√2 が定番）
    rollout_policy: str = "random"         # "corner_pref" ならコーナー優先ロールアウト

    class _Node:
        __slots__ = ("N","W","children","untried","color_to_move")
        def __init__(self, color_to_move:int, moves:List[Tuple[int,int]]):
            self.N = 0; self.W = 0.0
            self.children: Dict[Tuple[int,int], MCTSAgent._Node] = {}
            self.untried = list(moves)
            self.color_to_move = color_to_move

    def _rollout_move(self, board: ReversiBoard, color:int) -> Optional[Tuple[int,int]]:
        moves = board.list_valid_moves(color)
        if not moves: return None
        if self.rollout_policy == "corner_pref":
            for mv in moves:
                if mv in [(0,0),(0,7),(7,0),(7,7)]: return mv
        return random.choice(moves)

    def _simulate(self, board: ReversiBoard, color:int) -> float:
        """最後までランダム（orコーナー優先）で進め、勝ち=+1/負け=-1/引分=0 を返す"""
        cur = color; pass_cnt = 0
        while True:
            mv = self._rollout_move(board, cur)
            if mv is None:
                pass_cnt += 1
                if pass_cnt >= 2 or board.game_over():
                    b,w = board.score()
                    if b==w: return 0.0
                    win = BLACK if b>w else WHITE
                    return 1.0 if win==color else -1.0
                cur = BLACK if cur==WHITE else WHITE
                continue
            pass_cnt = 0
            board.apply_move(mv[0], mv[1], cur)
            cur = BLACK if cur==WHITE else WHITE

    def choose_move(self, board: ReversiBoard, color:int) -> Optional[Tuple[int,int]]:
        root_moves = board.list_valid_moves(color)
        if not root_moves: return None
        root = MCTSAgent._Node(color, root_moves)

        for _ in range(self.iterations):
            # Selection / Expansion
            path = []; b = board.copy(); node = root; cur = color; pass_cnt = 0
            while True:
                if node.untried:
                    mv = node.untried.pop()
                    b.apply_move(mv[0], mv[1], cur)
                    nxt = BLACK if cur==WHITE else WHITE
                    node.children[mv] = MCTSAgent._Node(nxt, b.list_valid_moves(nxt))
                    path.append((node, mv)); node = node.children[mv]
                    cur = nxt; pass_cnt = 0; break
                if not node.children:
                    pass_cnt += 1
                    if pass_cnt >= 2 or b.game_over(): break
                    cur = BLACK if cur==WHITE else WHITE
                    node.untried = b.list_valid_moves(cur)
                    continue
                # UCBで子を選択
                def ucb(n: MCTSAgent._Node):
                    if n.N == 0: return 1e9
                    return (n.W/n.N) + self.c_uct * math.sqrt(math.log(node.N + 1) / n.N)
                mv_sel, child_sel, best = None, None, -1e18
                for mv, ch in node.children.items():
                    val = ucb(ch)
                    if val > best: best, mv_sel, child_sel = val, mv, ch
                b.apply_move(mv_sel[0], mv_sel[1], cur)
                path.append((node, mv_sel)); node = child_sel
                cur = BLACK if cur==WHITE else WHITE; pass_cnt = 0
            # Rollout
            result = self._simulate(b, cur if pass_cnt==0 else (BLACK if cur==WHITE else WHITE))
            # Backprop（交互に視点反転）
            reward = result
            root.N += 1; root.W += reward
            for (parent, mv) in path:
                ch = parent.children[mv]
                ch.N += 1
                reward = -reward
                ch.W += reward

        # 最多訪問の手を採用（授業では「安定性が高い手」と説明）
        best_mv, bestN = None, -1
        for mv, ch in root.children.items():
            if ch.N > bestN: bestN, best_mv = ch.N, mv
        return best_mv if best_mv is not None else random.choice(root_moves)

__all__ = [
    "Agent","RandomAI","GreedyFlipAI","MobilityAI",
    "HeuristicAI","NegamaxAI","RLLinearAgent","MCTSAgent",
]
