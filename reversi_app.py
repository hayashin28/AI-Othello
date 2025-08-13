
# reversi_app.py — Tk UI（にあ調）／授業あんちょこ版（★スパークル復活）
# =============================================================================
# 変更点（要点）：
#  - 置きアニメ中に「星のスパークル」を描く処理を復活
#  - star_points() と draw_sparkles() を追加
#  - play_move() の place_anim フレームでスパークルを表示
# =============================================================================
import tkinter as tk
from tkinter import ttk
import math, random
from pathlib import Path

from reversi_core import ReversiBoard, EMPTY, BLACK, WHITE
from reversi_ai import HeuristicAI, RLLinearAgent  # 他AIも差し替え可

# --- 見た目（値を変えると授業で効果が分かりやすい） -------------------------
CELL_SIZE = 60          # マスの大きさ
PADDING   = 8           # 余白
BOARD_BG  = "#0f5a2a"   # 盤の色
GRID_COLOR= "#0b3d1e"   # 罫線の色

HINT_FLOWER_PETAL  = "#ff9ccf"  # ヒントの花びら
HINT_FLOWER_CENTER = "#ffd166"  # ヒント中心
STAR_COLOR         = "#ffe680"  # キラキラ色（やわらかい黄色）

ANIM_STEPS    = 10      # アニメのコマ数
ANIM_DELAY_MS = 15      # 1コマの待ち

# --- 便利ユーティリティ ------------------------------------------------------
def cell_bounds(row, col):
    """セルの矩形（左上/右下）を返す。カーソル→マス特定にも使用"""
    x0 = PADDING + col * CELL_SIZE
    y0 = PADDING + row * CELL_SIZE
    return x0, y0, x0+CELL_SIZE, y0+CELL_SIZE

def draw_board_bg(canvas):
    """背景とグリッド（まず最初にこれ）"""
    w = PADDING*2 + CELL_SIZE*8; h = PADDING*2 + CELL_SIZE*8
    canvas.delete("all")
    canvas.create_rectangle(0,0,w,h, fill="#0a3619", outline="")
    canvas.create_rectangle(PADDING-2, PADDING-2, w-PADDING+2, h-PADDING+2, fill=BOARD_BG, outline="#082a13", width=4)
    for i in range(9):
        x = PADDING + i*CELL_SIZE; y = PADDING + i*CELL_SIZE
        canvas.create_line(PADDING, y, w-PADDING, y, fill=GRID_COLOR)
        canvas.create_line(x, PADDING, x, h-PADDING, fill=GRID_COLOR)

# --- 色の補間（石のグラデに使用） --------------------------------------------
def _hex_to_rgb(h):
    h = h.lstrip("#"); return tuple(int(h[i:i+2],16) for i in (0,2,4))
def _rgb_to_hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0,min(255,int(v))) for v in rgb)
def _lerp(a,b,t): return a+(b-a)*t
def _lerp_color(c1,c2,t):
    r1,g1,b1=_hex_to_rgb(c1); r2,g2,b2=_hex_to_rgb(c2)
    return _rgb_to_hex((_lerp(r1,r2,t), _lerp(g1,g2,t), _lerp(b1,b2,t)))

# --- 石の描画（“平たい艶あり”を簡易再現） -----------------------------------
STONE_PALETTE = {
    BLACK: {"outer":"#1a1a1a","inner":"#2b2b2b","outline":"#111111","spec":"#d0d0d0","shadow":"#000000"},
    WHITE: {"outer":"#efefef","inner":"#ffffff","outline":"#cfcfcf","spec":"#ffffff","shadow":"#000000"},
}
def draw_stone(canvas, row, col, color, scale=1.0, tag=None):
    x0,y0,x1,y1 = cell_bounds(row,col); cx = (x0+x1)/2; cy = (y0+y1)/2
    r = (CELL_SIZE*0.44)*scale; pal = STONE_PALETTE[color]
    canvas.create_oval(cx-r+1, cy-r+1, cx+r+1, cy+r+1, fill=pal["shadow"], outline="", stipple="gray75", tags=tag)  # 影
    for i in range(5):  # ほんのりグラデ
        t=i/4; col_hex=_lerp_color(pal["outer"], pal["inner"], t*0.35); rr=r*(1-0.06*t)
        canvas.create_oval(cx-rr, cy-rr, cx+rr, cy+rr, fill=col_hex, outline="", tags=tag)
    hlr=r*0.18
    canvas.create_oval(cx-r*0.5, cy-r*0.55, cx-r*0.5+hlr, cy-r*0.55+hlr, fill=pal["spec"], outline="", stipple="gray50", tags=tag)
    canvas.create_oval(cx-r, cy-r, cx+r, cy+r, outline=pal["outline"], width=1, tags=tag)

def draw_stone_stretched(canvas, row, col, color, sy=1.0):
    """ひっくり返りの途中を楕円の縦縮みで表現（簡単で効果大）"""
    x0,y0,x1,y1 = cell_bounds(row,col); cx = (x0+x1)/2; cy = (y0+y1)/2
    rx = (CELL_SIZE*0.44); ry = rx * sy; pal = STONE_PALETTE[color]
    canvas.create_oval(cx-rx+1, cy-ry+1, cx+rx+1, cy+ry+1, fill=pal["shadow"], outline="", stipple="gray75")
    for i in range(5):
        t=i/4; col_hex=_lerp_color(pal["outer"], pal["inner"], t*0.35)
        rrx = rx*(1-0.06*t); rry = ry*(1-0.06*t)
        canvas.create_oval(cx-rrx, cy-rry, cx+rrx, cy+rry, fill=col_hex, outline="")
    canvas.create_oval(cx-rx*0.5, cy-ry*0.55, cx-rx*0.5+rx*0.18, cy-ry*0.55+rx*0.18, fill=pal["spec"], outline="", stipple="gray50")
    canvas.create_oval(cx-rx, cy-ry, cx+rx, cy+ry, outline=pal["outline"], width=1)

# --- 星形ポリゴンとスパークル描画 ---------------------------------------------
def star_points(cx, cy, r_outer, r_inner, points=5, rotation=0.0):
    """星形の頂点列（x1,y1,x2,y2, ...）を返す。"""
    pts = []
    ang0 = rotation
    for i in range(points*2):
        r = r_outer if i%2==0 else r_inner
        ang = ang0 + i*math.pi/points
        x = cx + r*math.cos(ang); y = cy + r*math.sin(ang)
        pts.extend((x,y))
    return pts

def draw_sparkles(canvas, row, col, phase: float):
    """置き始め〜置き終わりにかけて出るキラキラ（phase: 0→1）。
    透明度はstippleで近似、回転と縮小で消えていく演出。"""
    x0,y0,x1,y1 = cell_bounds(row,col)
    cx, cy = (x0+x1)/2, (y0+y1)/2
    canvas.delete("sparkle")
    # 星の大きさと回転
    base = CELL_SIZE*0.22*(1.0 - 0.6*phase)
    inner = base*0.45
    rot = phase * 2.6  # 回転量
    # stipple（粗くなるほど薄く見える）
    stipples = ["gray25","gray50","gray75"]
    sp = stipples[min(int(phase*3), 2)]
    # 3つ配置（120度ごと）
    for i in range(3):
        ang = i*2*math.pi/3 + rot
        ox = math.cos(ang)*CELL_SIZE*0.24
        oy = math.sin(ang)*CELL_SIZE*0.24
        pts = star_points(cx+ox, cy+oy, base, inner, points=5, rotation=rot+i*0.6)
        canvas.create_polygon(*pts, fill=STAR_COLOR, outline="", stipple=sp, tags="sparkle")

# --- お花ヒント ---------------------------------------------------------------
def draw_flower(canvas, cx, cy, size, petals=6, petal_color=HINT_FLOWER_PETAL, center_color=HINT_FLOWER_CENTER):
    """合法手の場所に“お花”を出して誘導（授業でウケるやつ）"""
    ring_r = size * 0.36; petal_r = size * 0.22
    for i in range(petals):
        ang = 2*math.pi*i/petals; px = cx + ring_r*math.cos(ang); py = cy + ring_r*math.sin(ang)
        canvas.create_oval(px-petal_r, py-petal_r, px+petal_r, py+petal_r, fill=petal_color, outline="", tags="hint")
    core_r = size * 0.18
    canvas.create_oval(cx-core_r, cy-core_r, cx+core_r, cy+core_r, fill=center_color, outline="", tags="hint")

# --- UI本体 -------------------------------------------------------------------
class ReversiUI:
    """状態＝盤・手番・フラグ、操作＝クリック/AI/パス、描画＝背景→石→ヒント→文字"""
    def __init__(self, root):
        root.title("にあの可愛いオセロ 🌸（ひみつ仕様はファイル名だけね）")
        self.root = root
        # ゲーム状態
        self.board = ReversiBoard(); self.board.reset()
        self.turn = BLACK; self.human_color = BLACK; self.cpu_color = WHITE
        self.learn_color = self.cpu_color
        self.is_animating = False; self.last_move = None
        self.show_hints = tk.BooleanVar(value=True)

        # AI（授業ではここを差し替えデモしやすい）
        self.heur = HeuristicAI()
        self.rl = RLLinearAgent(learn_color=self.learn_color); self.rl.load()

        # 設定フラグ
        self.use_rl = tk.BooleanVar(value=True)     # True:RL / False:Heuristic
        self.selfplay = tk.BooleanVar(value=False)  # CPU vs CPU

        # 盤キャンバス＋ボタン郡
        w = PADDING*2 + CELL_SIZE*8; h = PADDING*2 + CELL_SIZE*8
        self.canvas = tk.Canvas(root, width=w, height=h, bg="#0a3619", highlightthickness=0)
        self.canvas.grid(row=0, column=0, columnspan=7, padx=8, pady=8)
        self.canvas.bind("<Button-1>", self.on_click)

        ttk.Style().configure("TButton", padding=6)
        ttk.Checkbutton(root, text="有効手をお花で表示 🌸", variable=self.show_hints, command=self.redraw).grid(row=1, column=0, sticky="w", padx=8)
        ttk.Button(root, text="新しい対局", command=self.new_game).grid(row=1, column=1, sticky="ew", padx=4)
        ttk.Button(root, text="先手/後手 交代", command=self.swap_sides).grid(row=1, column=2, sticky="ew", padx=4)
        ttk.Button(root, text="パス", command=self.pass_turn).grid(row=1, column=3, sticky="ew", padx=4)
        ttk.Button(root, text="終了判定", command=self.check_end).grid(row=1, column=4, sticky="ew", padx=4)
        ttk.Checkbutton(root, text="学習AIを使う 🤖", variable=self.use_rl).grid(row=1, column=5, sticky="e", padx=8)
        ttk.Checkbutton(root, text="自己対局（CPU vs CPU）", variable=self.selfplay, command=self.on_toggle_selfplay).grid(row=1, column=6, sticky="e", padx=8)

        ttk.Button(root, text="重みリセット", command=self.rl_reset).grid(row=2, column=5, sticky="e", padx=4)
        ttk.Label(root, text="（終局時に自動保存）", foreground="#666").grid(row=2, column=6, sticky="w")

        self.status = tk.StringVar(value="黒番（あなた）です。にあ、応援してるよ💖")
        ttk.Label(root, textvariable=self.status, font=("", 11)).grid(row=2, column=0, columnspan=5, sticky="w", padx=8)

        self.redraw()
        self.root.after(150, self.maybe_auto_turn)  # 初回の自動判定

    # --- 画面再描画 -----------------------------------------------------------
    def redraw(self):
        draw_board_bg(self.canvas)
        if self.show_hints.get():
            for r,c in self.board.list_valid_moves(self.turn):
                x0,y0,x1,y1 = cell_bounds(r,c); cx, cy = (x0+x1)/2, (y0+y1)/2
                draw_flower(self.canvas, cx, cy, size=CELL_SIZE*0.55)
        for r in range(8):
            for c in range(8):
                v = self.board.grid[r][c]
                if v in (BLACK, WHITE): draw_stone(self.canvas, r, c, v)
        b,w = self.board.score()
        if self.selfplay.get(): turn_txt = "黒番（CPU）" if self.turn==BLACK else "白番（CPU）"
        else:
            turn_txt = ("黒番（あなた）" if self.turn==self.human_color else
                        "白番（あなた）" if (self.turn!=self.human_color and self.turn==WHITE) else
                        "白番（CPU）" if self.turn==self.cpu_color else "黒番（CPU）")
        self.status.set(f"黒: {b} / 白: {w}　|　{turn_txt}")

    # --- 入力（人の手） -------------------------------------------------------
    def on_click(self, e):
        """クリック→座標→合法チェック→置く→手番交代→自動判定"""
        if self.selfplay.get(): return
        if self.is_animating or self.turn != self.human_color: return
        col = int((e.x - PADDING) // CELL_SIZE); row = int((e.y - PADDING) // CELL_SIZE)
        if not (0 <= row < 8 and 0 <= col < 8): return
        if not self.board.is_valid_move(row, col, self.turn): return
        self.play_move(row, col, self.turn, sparkle=True)
        self.turn = WHITE if self.turn==BLACK else BLACK
        self.redraw()

    # --- 自動手（CPU番 or 自己対局） -----------------------------------------
    def on_toggle_selfplay(self):
        if self.selfplay.get():
            self.root.after(120, self.maybe_auto_turn)

    def maybe_auto_turn(self):
        if self.is_animating or self.board.game_over(): return
        if self.selfplay.get() or self.turn == self.cpu_color:
            self.ai_turn(self.turn)

    def _agent(self):
        return self.rl if self.use_rl.get() else self.heur

    def ai_turn(self, color):
        """AIに一手打たせる（パス処理/連続手にも対応）"""
        if self.is_animating or self.board.game_over(): return
        agent = self._agent()
        mv = agent.choose_move(self.board, color)
        if mv is None:
            self.turn = WHITE if self.turn==BLACK else BLACK
            who = "黒" if (color==BLACK) else "白"
            self.status.set(f"{who}はパスです。")
            self.redraw()
            if not self.board.game_over():
                self.root.after(220, self.maybe_auto_turn)
            return
        r,c = mv
        self.play_move(r, c, color, sparkle=True)
        self.turn = WHITE if self.turn==BLACK else BLACK
        self.redraw()
        if not self.board.list_valid_moves(self.turn) and not self.board.game_over():
            self.status.set("パス発生。もう一度CPUの番です。")
            self.turn = WHITE if self.turn==BLACK else BLACK
            self.root.after(220, self.maybe_auto_turn)
        else:
            self.root.after(120, self.maybe_auto_turn)

    # --- アニメ（置く→返す） --------------------------------------------------
    def play_move(self, row, col, color, sparkle=False):
        self.is_animating = True; self.last_move = (row, col)
        temp = self.board.copy(); flipped = temp.apply_move(row, col, color)
        steps = ANIM_STEPS
        def place_anim(i=0):
            self.redraw()
            # 置き石の拡大
            draw_stone(self.canvas, row, col, color, scale=(0.2 + 0.8*(i/steps)), tag="placing")
            # ★ スパークル（phase 0→1）
            if sparkle:
                phase = i / steps
                draw_sparkles(self.canvas, row, col, phase)
            if i < steps:
                self.root.after(ANIM_DELAY_MS, place_anim, i+1)
            else:
                self.canvas.delete("placing")
                self.canvas.delete("sparkle")
                self.board.apply_move(row, col, color); self.redraw()
                self.flip_anim(flipped, color, on_done=self.done_anim)
        place_anim()

    def flip_anim(self, flipped, color, on_done=None):
        if not flipped:
            if on_done: on_done(); return
        steps = ANIM_STEPS; opp = BLACK if color == WHITE else WHITE
        def frame(i=0):
            self.redraw(); k = i/steps
            for (r,c) in flipped:
                if k < 0.5: draw_stone_stretched(self.canvas, r, c, opp, sy=max(0.05, 1.0-(k*2.0)))
                else:       draw_stone_stretched(self.canvas, r, c, color, sy=max(0.05, (k-0.5)*2.0))
            if i < steps: self.root.after(ANIM_DELAY_MS, frame, i+1)
            else:
                self.redraw()
                if on_done: on_done()
        frame()

    def done_anim(self):
        self.is_animating = False
        if self.board.game_over(): self.on_game_end(); return
        self.root.after(120, self.maybe_auto_turn)

    # --- 操作系（新規/交代/パス/終了/学習） ------------------------------------
    def new_game(self):
        if self.is_animating: return
        self.board.reset()
        self.turn = BLACK if self.human_color==BLACK else WHITE
        self.status.set("新しい対局、開始です。")
        self.redraw(); self.root.after(120, self.maybe_auto_turn)

    def swap_sides(self):
        if self.is_animating: return
        self.human_color, self.cpu_color = self.cpu_color, self.human_color
        self.learn_color = self.cpu_color; self.rl.learn_color = self.learn_color
        self.turn = BLACK; self.board.reset()
        self.status.set("先後を交代しました。")
        self.redraw(); self.root.after(180, self.maybe_auto_turn)

    def pass_turn(self):
        if self.is_animating or self.board.game_over(): return
        if self.board.list_valid_moves(self.turn):
            self.status.set("まだ着手できます（パス不可）"); return
        self.turn = WHITE if self.turn==BLACK else BLACK
        self.redraw(); self.root.after(120, self.maybe_auto_turn)

    def check_end(self):
        if self.board.game_over(): self.on_game_end()
        else: self.status.set("まだ終局ではありません。")

    def rl_reset(self):
        self.rl.reset_weights()
        self.status.set("学習重みをリセットしました。")

    def on_game_end(self):
        b,w = self.board.score()
        if b == w:
            msg = f"対局終了：黒 {b} – 白 {w}（引き分け）"; reward = 0.0
        else:
            winner_color = BLACK if b > w else WHITE
            winner_side = "CPU" if self.selfplay.get() else ("あなた" if winner_color == self.human_color else "CPU")
            color_ja = "黒" if winner_color == BLACK else "白"
            msg = f"対局終了：黒 {b} – 白 {w}。{color_ja}（{winner_side}）の勝ち！"
            reward = 1.0 if winner_color == self.learn_color else -1.0
        self.status.set(msg)
        if self.use_rl.get(): self.rl.on_game_end(reward)

# --- エントリーポイント ------------------------------------------------------
if __name__ == "__main__":
    root = tk.Tk()
    app = ReversiUI(root)
    root.mainloop()
