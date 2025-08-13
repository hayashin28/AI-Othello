import tkinter as tk
from tkinter import messagebox
import random, math, copy

# ===== 基本設定 =====
BOARD_SIZE = 8
CELL_SIZE = 60
PADDING = 6
EMPTY, BLACK, WHITE = 0, 1, 2

BOARD_BG = "#0f5a2a"
GRID_COLOR = "#0b3d1e"
HINT_HEART_COLOR = "#ffb7c5"

ANIM_STEPS = 8
ANIM_DELAY_MS = 12

# Othelloでよく使われる重み（定石風）
WEIGHTS = [
    [100, -20, 10,  5,  5, 10, -20, 100],
    [-20, -50, -2, -2, -2, -2, -50, -20],
    [ 10,  -2,  3,  2,  2,  3,  -2,  10],
    [  5,  -2,  2,  1,  1,  2,  -2,   5],
    [  5,  -2,  2,  1,  1,  2,  -2,   5],
    [ 10,  -2,  3,  2,  2,  3,  -2,  10],
    [-20, -50, -2, -2, -2, -2, -50, -20],
    [100, -20, 10,  5,  5, 10, -20, 100],
]

def init_board():
    b = [[EMPTY]*BOARD_SIZE for _ in range(BOARD_SIZE)]
    b[3][3], b[3][4], b[4][3], b[4][4] = WHITE, BLACK, BLACK, WHITE
    return b

def in_bounds(r,c):
    return 0 <= r < BOARD_SIZE and 0 <= c < BOARD_SIZE

def is_valid_move(board, row, col, color):
    if not in_bounds(row,col) or board[row][col] != EMPTY: return False
    opp = BLACK if color == WHITE else WHITE
    dirs = [(-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1)]
    for dr, dc in dirs:
        r, c = row+dr, col+dc
        seen = False
        while in_bounds(r,c):
            if board[r][c] == opp:
                seen = True
            elif board[r][c] == color and seen:
                return True
            else:
                break
            r += dr; c += dc
    return False

def get_valid_moves(board, color):
    return [(r,c) for r in range(BOARD_SIZE) for c in range(BOARD_SIZE) if is_valid_move(board,r,c,color)]

def place_piece(board, row, col, color):
    board[row][col] = color
    opp = BLACK if color == WHITE else WHITE
    dirs = [(-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1)]
    for dr, dc in dirs:
        r, c = row+dr, col+dc
        flips = []
        while in_bounds(r,c):
            if board[r][c] == opp:
                flips.append((r,c))
            elif board[r][c] == color:
                for rr, cc in flips:
                    board[rr][cc] = color
                break
            else:
                break
            r += dr; c += dc

def count_pieces(board):
    return sum(row.count(BLACK) for row in board), sum(row.count(WHITE) for row in board)

def simulate_move(board, move, color):
    """盤をコピーして着手結果を返す"""
    nb = copy.deepcopy(board)
    place_piece(nb, move[0], move[1], color)
    return nb

# ===== 見た目：クラシック石 =====
def draw_classic_stone(canvas, x1, y1, x2, y2, color):
    if color == BLACK:
        fill_base, edge, rim = "#111", "#000", "#2b2b2b"
    else:
        fill_base, edge, rim = "#f7f7f7", "#cfcfcf", "#e9e9e9"
    stone_id = canvas.create_oval(x1, y1, x2, y2, fill=fill_base, outline=edge, width=2)
    inset = 3
    canvas.create_oval(x1+inset, y1+inset, x2-inset, y2-inset, outline=rim, width=1)
    return stone_id

# ===== CPU手：難易度 =====
def cpu_random(board, color):
    moves = get_valid_moves(board, color)
    return random.choice(moves) if moves else None

def cpu_smart(board, color):
    """重み＋可動性（次の手の多さ）で評価"""
    moves = get_valid_moves(board, color)
    if not moves: return None
    opp = BLACK if color == WHITE else WHITE

    def score(move):
        r, c = move
        s = WEIGHTS[r][c] * 10  # 位置重みを強めに
        # ひっくり返した後の相手可動性を減点（相手の手を減らすほど良い）
        nb = simulate_move(board, move, color)
        opp_mobility = len(get_valid_moves(nb, opp))
        my_mobility  = len(get_valid_moves(nb, color))
        s += (my_mobility - opp_mobility) * 2
        return s

    best = max(moves, key=score)
    return best

# ===== 本体 =====
class OthelloGame:
    def __init__(self, root):
        self.root = root
        self.root.title("Othello - Extended Sparkle Edition")

        # 状態
        self.board = init_board()
        self.turn = BLACK
        self.history = []          # (board, turn) を積む
        self.show_hints = True     # ♥ヒント表示
        self.star_count = 3        # 周囲に散らす★個数（最低値）
        self.star_rainbow = True   # レインボー★
        self.anim_speed = 1.0      # アニメ倍率（小さいほど速い）
        self.cpu_level = "smart"   # "easy" or "smart"
        self.hover_cell = None
        self.last_placed = None

        # UI：上部コントロール
        top = tk.Frame(root, bg="#0b3d1e")
        top.pack(fill="x")

        tk.Label(top, text="CPU:", fg="white", bg="#0b3d1e").pack(side="left", padx=(8,4))
        self.cpu_var = tk.StringVar(value="smart")
        tk.OptionMenu(top, self.cpu_var, "easy", "smart", command=self.on_cpu_changed).pack(side="left")

        self.hint_btn = tk.Button(top, text="♥ ヒント: ON", command=self.toggle_hints)
        self.hint_btn.pack(side="left", padx=6)

        self.undo_btn = tk.Button(top, text="⟲ Undo (U)", command=self.undo)
        self.undo_btn.pack(side="left", padx=6)

        tk.Label(top, text="★数", fg="white", bg="#0b3d1e").pack(side="left", padx=(12,4))
        self.star_scale = tk.Scale(top, from_=1, to=6, orient="horizontal", length=100,
                                   command=self.on_star_changed)
        self.star_scale.set(self.star_count)
        self.star_scale.pack(side="left")

        self.rainbow_var = tk.BooleanVar(value=self.star_rainbow)
        tk.Checkbutton(top, text="レインボー★", var=self.rainbow_var,
                       command=self.on_rainbow_changed, bg="#0b3d1e", fg="white",
                       selectcolor="#0b3d1e", activebackground="#0b3d1e").pack(side="left", padx=6)

        tk.Label(top, text="アニメ速度", fg="white", bg="#0b3d1e").pack(side="left", padx=(12,4))
        self.speed_scale = tk.Scale(top, from_=0.5, to=2.0, resolution=0.1, orient="horizontal",
                                    length=120, command=self.on_speed_changed)
        self.speed_scale.set(self.anim_speed)
        self.speed_scale.pack(side="left")

        # 盤キャンバス
        self.canvas = tk.Canvas(root, width=BOARD_SIZE*CELL_SIZE, height=BOARD_SIZE*CELL_SIZE,
                                bg=BOARD_BG, highlightthickness=0)
        self.canvas.pack()

        # イベント
        self.canvas.bind("<Button-1>", self.on_click)
        self.canvas.bind("<Motion>", self.on_motion)
        root.bind("<Key>", self.on_key)

        self.heart_font_family = "Segoe UI Symbol"
        self.star_font_family = "Segoe UI Symbol"

        self.draw_board(True)

    # ---- UIハンドラ ----
    def on_cpu_changed(self, *_):
        self.cpu_level = self.cpu_var.get()

    def toggle_hints(self):
        self.show_hints = not self.show_hints
        self.hint_btn.config(text=f"♥ ヒント: {'ON' if self.show_hints else 'OFF'}")
        self.draw_board()

    def undo(self):
        if self.history:
            self.board, self.turn, self.last_placed = self.history.pop()
            self.draw_board()
        else:
            messagebox.showinfo("Undo", "これ以上戻せません。")

    def on_star_changed(self, val):
        self.star_count = int(float(val))

    def on_rainbow_changed(self):
        self.star_rainbow = self.rainbow_var.get()

    def on_speed_changed(self, val):
        self.anim_speed = float(val)

    # ---- 盤描画 ----
    def draw_board(self, initial=False):
        self.canvas.delete("all")
        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                x1, y1 = c*CELL_SIZE, r*CELL_SIZE
                x2, y2 = x1+CELL_SIZE, y1+CELL_SIZE
                fill = BOARD_BG if (r+c)%2==0 else "#0e5326"
                self.canvas.create_rectangle(x1, y1, x2, y2, fill=fill, outline=GRID_COLOR, width=2)

        if self.show_hints:
            for (r, c) in get_valid_moves(self.board, self.turn):
                cx = c*CELL_SIZE + CELL_SIZE//2
                cy = r*CELL_SIZE + CELL_SIZE//2
                self.canvas.create_text(cx, cy, text="♥", fill=HINT_HEART_COLOR,
                                        font=(self.heart_font_family, 18, "bold"))

        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                if self.board[r][c] != EMPTY:
                    self.draw_stone_at_cell(r, c, self.board[r][c])

        if self.hover_cell and is_valid_move(self.board, *self.hover_cell, self.turn):
            r, c = self.hover_cell
            x1 = c*CELL_SIZE + PADDING
            y1 = r*CELL_SIZE + PADDING
            x2 = (c+1)*CELL_SIZE - PADDING
            y2 = (r+1)*CELL_SIZE - PADDING
            outline = "#ffffff" if self.turn == BLACK else "#000000"
            self.canvas.create_oval(x1, y1, x2, y2, outline=outline, width=2, dash=(4,3))

        if self.last_placed:
            r, c = self.last_placed
            x1 = c*CELL_SIZE + PADDING-2
            y1 = r*CELL_SIZE + PADDING-2
            x2 = (c+1)*CELL_SIZE - PADDING+2
            y2 = (r+1)*CELL_SIZE - PADDING+2
            self.canvas.create_oval(x1, y1, x2, y2, outline="#ffd9ec", width=2)

    def draw_stone_at_cell(self, r, c, color):
        x1 = c*CELL_SIZE + PADDING
        y1 = r*CELL_SIZE + PADDING
        x2 = (c+1)*CELL_SIZE - PADDING
        y2 = (r+1)*CELL_SIZE - PADDING
        draw_classic_stone(self.canvas, x1, y1, x2, y2, color)

    def animate_place(self, r, c, color):
        speed = max(0.2, min(3.0, self.anim_speed))
        cx, cy = c*CELL_SIZE+CELL_SIZE/2, r*CELL_SIZE+CELL_SIZE/2
        max_rad = (CELL_SIZE/2)-PADDING
        steps = max(2, int(ANIM_STEPS / speed))
        delay = max(1, int(ANIM_DELAY_MS / speed))
        for i in range(1, steps+1):
            scale = i/steps
            rad = max_rad*scale
            x1, y1, x2, y2 = cx-rad, cy-rad, cx+rad, cy+rad
            temp_id = draw_classic_stone(self.canvas, x1, y1, x2, y2, color)
            self.canvas.update()
            self.root.after(delay)
            self.canvas.delete(temp_id)
        self.draw_stone_at_cell(r, c, color)

    # ---- 置いた直後の“★きらきら” ----
    def pop_stars(self, r, c):
        cx = c*CELL_SIZE + CELL_SIZE//2
        cy = r*CELL_SIZE + CELL_SIZE//2
        speed = max(0.2, min(3.0, self.anim_speed))
        count = max(0, self.star_count)

        def rainbow(i):
            # きれいな虹色（HSV→RGB近似）
            hue = (i * 0.25) % 1.0
            return hsv_to_hex(hue, 0.85, 1.0)

        stars = []
        # 中央大きめ★
        stars.append({"x": cx, "y": cy, "size": 28, "color": "#ffd76a"})

        # 周囲に散らす
        for i in range(count):
            angle = random.uniform(0, 2*math.pi)
            dist = random.randint(15, 28)
            sx = cx + dist*math.cos(angle)
            sy = cy + dist*math.sin(angle)
            col = rainbow(i) if self.star_rainbow else "#fff59d"
            stars.append({"x": sx, "y": sy, "size": random.randint(12, 18), "color": col})

        steps = int(6 / speed) if speed > 0 else 6
        steps = max(3, steps)
        for step in range(steps):
            ids = []
            for i, st in enumerate(stars):
                # すこし外へ拡散
                dx = (st["x"]-cx) * (step/steps) * 0.35
                dy = (st["y"]-cy) * (step/steps) * 0.35
                size = st["size"] + step
                color = st["color"]
                ids.append(self.canvas.create_text(cx+dx, cy+dy, text="★",
                                                   fill=color,
                                                   font=(self.star_font_family, size, "bold")))
            self.canvas.update()
            self.root.after(int(40 / speed))
            for i in ids:
                self.canvas.delete(i)

    # ---- 入力系 ----
    def on_motion(self, event):
        col, row = event.x//CELL_SIZE, event.y//CELL_SIZE
        new_hover = (row, col)
        if new_hover != self.hover_cell:
            self.hover_cell = new_hover
            self.draw_board()

    def on_click(self, event):
        col, row = event.x//CELL_SIZE, event.y//CELL_SIZE
        if not in_bounds(row,col): return
        if is_valid_move(self.board, row, col, self.turn):
            # 履歴保存（Undo用）
            self.history.append((copy.deepcopy(self.board), self.turn, self.last_placed))
            place_piece(self.board, row, col, self.turn)
            self.last_placed = (row, col)
            self.animate_place(row, col, self.turn)
            self.pop_stars(row, col)
            self.turn = WHITE if self.turn==BLACK else BLACK
            self.draw_board()
            self.root.update()
            self.cpu_turn()
        else:
            messagebox.showwarning("Invalid Move", "そこには置けません…なのです。")

    def on_key(self, event):
        key = event.keysym.lower()
        if key == 'u':
            self.undo()
        elif key == 'h':
            self.toggle_hints()

    # ---- CPU ----
    def cpu_turn(self):
        self.root.after(380, self._cpu_turn)

    def _cpu_turn(self):
        moves = get_valid_moves(self.board, self.turn)
        if moves:
            mv = cpu_random(self.board, self.turn) if self.cpu_level=="easy" else cpu_smart(self.board, self.turn)
            # 履歴保存（Undo用）
            self.history.append((copy.deepcopy(self.board), self.turn, self.last_placed))
            place_piece(self.board, mv[0], mv[1], self.turn)
            self.last_placed = (mv[0], mv[1])
            self.animate_place(mv[0], mv[1], self.turn)
            self.pop_stars(mv[0], mv[1])
        self.turn = WHITE if self.turn==BLACK else BLACK
        self.draw_board()
        self.check_game_over()

    def check_game_over(self):
        if not get_valid_moves(self.board, BLACK) and not get_valid_moves(self.board, WHITE):
            b, w = count_pieces(self.board)
            if b > w: result = "黒の勝ち！"
            elif w > b: result = "白の勝ち！"
            else: result = "引き分け！"
            messagebox.showinfo("ゲーム終了", f"黒: {b} / 白: {w}\n{result}")
            self.root.destroy()

# ---- 小物：HSV→RGBの超簡易変換（虹色用） ----
def hsv_to_hex(h, s, v):
    i = int(h*6)
    f = h*6 - i
    p = v*(1-s)
    q = v*(1-f*s)
    t = v*(1-(1-f)*s)
    i = i % 6
    if   i==0: r,g,b = v,t,p
    elif i==1: r,g,b = q,v,p
    elif i==2: r,g,b = p,v,t
    elif i==3: r,g,b = p,q,v
    elif i==4: r,g,b = t,p,v
    else:      r,g,b = v,p,q
    return "#{:02x}{:02x}{:02x}".format(int(r*255), int(g*255), int(b*255))

# ===== 実行 =====
if __name__ == "__main__":
    root = tk.Tk()
    game = OthelloGame(root)
    root.mainloop()
