
# reversi_core.py
# =============================================================================
# 🧠 授業あんちょこ（最初にここだけ読めばOK）
# -----------------------------------------------------------------------------
# 役割   : ルールの心臓部。UIやAIから独立。テストしやすい。
# 重要語 : EMPTY=0, BLACK=1, WHITE=2 / 8方向DIRECTIONS / 8x8盤
# 最重要 : ① is_valid_move() … 合法手か判定
#          ② list_valid_moves() … 合法手の一覧
#          ③ apply_move() … 置いてひっくり返す
# 覚える : 「合法手の条件 = 相手石を1枚以上はさみ、その先が自分の石」
# 使い方 : board = ReversiBoard(); board.reset()
#          if board.is_valid_move(r,c,color): board.apply_move(r,c,color)
# =============================================================================
from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Tuple

# --- 定数（授業で毎回板書する3つ） ------------------------------------------
EMPTY, BLACK, WHITE = 0, 1, 2  # 空=0, 黒=1, 白=2（数字で管理すると配列が楽）
DIRECTIONS = [                 # 8方向に直進チェック（同じ処理を回すコツ）
    (-1,-1),(-1,0),(-1,1),
    ( 0,-1),        ( 0, 1),
    ( 1,-1),( 1,0),( 1, 1)
]
BOARD_SIZE = 8                 # 8x8 の正方盤

Coord = Tuple[int, int]        # (row, col) タプル型

@dataclass
class ReversiBoard:
    """オセロ/リバーシの盤データ。

    grid: 8x8の整数グリッド（EMPTY/BLACK/WHITE）
    """
    grid: List[List[int]] = field(default_factory=lambda: [[EMPTY]*BOARD_SIZE for _ in range(BOARD_SIZE)])

    # --- 初期配置 -------------------------------------------------------------
    def reset(self) -> None:
        """中央4石の定位置に戻す（黒=先手、白=後手の一般形）"""
        self.grid = [[EMPTY]*BOARD_SIZE for _ in range(BOARD_SIZE)]
        self.grid[3][3] = WHITE; self.grid[3][4] = BLACK
        self.grid[4][3] = BLACK; self.grid[4][4] = WHITE

    def copy(self) -> 'ReversiBoard':
        """探索やアニメ用にディープコピーを返す（副作用を避けるコツ）"""
        return ReversiBoard([row[:] for row in self.grid])

    # --- 小ネタ：盤内チェック -------------------------------------------------
    def inside(self, r:int, c:int) -> bool:
        """(r,c) が 0..7 の範囲なら True（配列の基本）"""
        return 0 <= r < BOARD_SIZE and 0 <= c < BOARD_SIZE

    # --- ① 合法手判定のコア ---------------------------------------------------
    def is_valid_move(self, row:int, col:int, color:int) -> bool:
        """(row,col) に color を置けるか？
        条件：置いたマスから8方向のどれかで
             1) 相手石を1枚以上並べて
             2) その先が自分の石で止まる（=はさめる）
        """
        if not self.inside(row, col) or self.grid[row][col] != EMPTY:
            return False
        opp = BLACK if color == WHITE else WHITE
        for dr, dc in DIRECTIONS:
            r, c = row+dr, col+dc
            seen_opp = False           # 相手石を1枚でも踏んだか？
            # 相手石が続く間は前進
            while self.inside(r,c) and self.grid[r][c] == opp:
                seen_opp = True
                r += dr; c += dc
            # 相手石の列の先が自分色なら「はさめた」＝合法
            if seen_opp and self.inside(r,c) and self.grid[r][c] == color:
                return True
        return False

    # --- ② 合法手の一覧 -------------------------------------------------------
    def list_valid_moves(self, color:int) -> List[Coord]:
        """色ごとの合法手をぜんぶ返す（UIでハイライトする時にも便利）"""
        return [(r,c) for r in range(BOARD_SIZE) for c in range(BOARD_SIZE) if self.is_valid_move(r,c,color)]

    # --- ③ 置く＆ひっくり返す -------------------------------------------------
    def apply_move(self, row:int, col:int, color:int) -> List[Coord]:
        """実際に石を置いて、裏返った座標リストを返す（アニメにも使える）"""
        opp = BLACK if color == WHITE else WHITE
        flipped: List[Coord] = []
        self.grid[row][col] = color
        for dr, dc in DIRECTIONS:
            path: List[Coord] = []     # ここに相手石の連なりを一時保存
            r, c = row+dr, col+dc
            while self.inside(r,c) and self.grid[r][c] == opp:
                path.append((r,c)); r += dr; c += dc
            # 先が自分色なら path を丸ごと反転
            if self.inside(r,c) and self.grid[r][c] == color and path:
                for pr, pc in path:
                    self.grid[pr][pc] = color
                flipped.extend(path)
        return flipped

    # --- おまけ（スコアと終局） ----------------------------------------------
    def score(self) -> Tuple[int,int]:
        """(黒の枚数, 白の枚数) を返す。勝敗はこれで決めるだけ"""
        b = sum(cell == BLACK for row in self.grid for cell in row)
        w = sum(cell == WHITE for row in self.grid for cell in row)
        return b, w

    def game_over(self) -> bool:
        """両者とも合法手が無い（連続パス）なら True"""
        return not self.list_valid_moves(BLACK) and not self.list_valid_moves(WHITE)
