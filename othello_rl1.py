import tkinter as tk
from tkinter import messagebox
import random
import math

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

# ===== 盤面ロジック =====
def init_board():
    b = [[EMPTY]*BOARD_SIZE for _ in range(BOARD_SIZE)]
    b[3][3], b[3][4], b[4][3], b[4][4] = WHITE, BLACK, BLACK, WHITE
    return b

def is_valid_move(board, row, col, color):
    if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
        return False
    if board[row][col] != EMPTY:
        return False
    opp = BLACK if color == WHITE else WHITE
    dirs = [(-1,-1),(-1,0),(-1,1),
            (0,-1),       (0,1),
            (1,-1),(1,0),(1,1)]
    for dr, dc in dirs:
        r, c = row+dr, col+dc
        seen = False
        while 0 <= r < BOARD_SIZE and 0 <= c < BOARD_SIZE:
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
    dirs = [(-1,-1),(-1,0),(-1,1),
            (0,-1),       (0,1),
            (1,-1),(1,0),(1,1)]
    for dr, dc in dirs:
        r, c = row+dr, col+dc
        flips = []
        while 0 <= r < BOARD_SIZE and 0 <= c < BOARD_SIZE:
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

# ===== メインクラス =====
class OthelloGame:
    def __init__(self, root):
        self.root = root
        self.root.title("Othello - Sparkle Edition")
        self.board = init_board()
        self.turn = BLACK
        self.canvas = tk.Canvas(root, width=BOARD_SIZE*CELL_SIZE, height=BOARD_SIZE*CELL_SIZE, bg=BOARD_BG, highlightthickness=0)
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self.on_click)
        self.canvas.bind("<Motion>", self.on_motion)
        self.hover_cell = None
        self.last_placed = None
        self.heart_font_family = "Segoe UI Symbol"
        self.star_font_family = "Segoe UI Symbol"
        self.draw_board(True)

    def draw_board(self, initial=False):
        self.canvas.delete("all")
        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                x1, y1 = c*CELL_SIZE, r*CELL_SIZE
                x2, y2 = x1+CELL_SIZE, y1+CELL_SIZE
                fill = BOARD_BG if (r+c)%2==0 else "#0e5326"
                self.canvas.create_rectangle(x1, y1, x2, y2, fill=fill, outline=GRID_COLOR, width=2)

        for (r, c) in get_valid_moves(self.board, self.turn):
            cx = c*CELL_SIZE + CELL_SIZE//2
            cy = r*CELL_SIZE + CELL_SIZE//2
            self.canvas.create_text(cx, cy, text="♥", fill=HINT_HEART_COLOR, font=(self.heart_font_family, 18, "bold"))

        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                if self.board[r][c] != EMPTY:
                    self.draw_stone_at_cell(r, c, self.board[r][c])

        if self.hover_cell and is_valid_move(self.board, *self.hover_cell, self.turn):
            r, c = self.hover_cell
            x1, y1 = c*CELL_SIZE+PADDING, r*CELL_SIZE+PADDING
            x2, y2 = (c+1)*CELL_SIZE-PADDING, (r+1)*CELL_SIZE-PADDING
            outline = "#fff" if self.turn==BLACK else "#000"
            self.canvas.create_oval(x1, y1, x2, y2, outline=outline, width=2, dash=(4,3))

        if self.last_placed:
            r, c = self.last_placed
            x1, y1 = c*CELL_SIZE+PADDING-2, r*CELL_SIZE+PADDING-2
            x2, y2 = (c+1)*CELL_SIZE-PADDING+2, (r+1)*CELL_SIZE-PADDING+2
            self.canvas.create_oval(x1, y1, x2, y2, outline="#ffd9ec", width=2)

    def draw_stone_at_cell(self, r, c, color):
        x1, y1 = c*CELL_SIZE+PADDING, r*CELL_SIZE+PADDING
        x2, y2 = (c+1)*CELL_SIZE-PADDING, (r+1)*CELL_SIZE-PADDING
        draw_classic_stone(self.canvas, x1, y1, x2, y2, color)

    def animate_place(self, r, c, color):
        cx, cy = c*CELL_SIZE+CELL_SIZE/2, r*CELL_SIZE+CELL_SIZE/2
        max_rad = (CELL_SIZE/2)-PADDING
        for i in range(1, ANIM_STEPS+1):
            scale = i/ANIM_STEPS
            rad = max_rad*scale
            x1, y1, x2, y2 = cx-rad, cy-rad, cx+rad, cy+rad
            temp_id = draw_classic_stone(self.canvas, x1, y1, x2, y2, color)
            self.canvas.update()
            self.root.after(ANIM_DELAY_MS)
            self.canvas.delete(temp_id)
        self.draw_stone_at_cell(r, c, color)

    def pop_stars(self, r, c):
        cx = c*CELL_SIZE + CELL_SIZE//2
        cy = r*CELL_SIZE + CELL_SIZE//2

        stars = []
        # 中央大きめ★
        stars.append({"x": cx, "y": cy, "size": 28, "color": "#ffd76a"})

        # 小さな★を3〜4個ランダム配置
        for _ in range(random.randint(3,4)):
            angle = random.uniform(0, 2*math.pi)
            dist = random.randint(15, 25)
            sx = cx + dist*math.cos(angle)
            sy = cy + dist*math.sin(angle)
            stars.append({"x": sx, "y": sy, "size": random.randint(12, 18), "color": "#fff59d"})

        # アニメ表示
        for step in range(5):
            ids = []
            for st in stars:
                ids.append(self.canvas.create_text(st["x"], st["y"], text="★",
                                                   fill=st["color"],
                                                   font=(self.star_font_family, st["size"] + step, "bold")))
            self.canvas.update()
            self.root.after(40)
            for i in ids:
                self.canvas.delete(i)

    def on_motion(self, event):
        col, row = event.x//CELL_SIZE, event.y//CELL_SIZE
        new_hover = (row, col)
        if new_hover != self.hover_cell:
            self.hover_cell = new_hover
            self.draw_board()

    def on_click(self, event):
        col, row = event.x//CELL_SIZE, event.y//CELL_SIZE
        if 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE and is_valid_move(self.board, row, col, self.turn):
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

    def cpu_turn(self):
        self.root.after(420, self._cpu_turn)

    def _cpu_turn(self):
        moves = get_valid_moves(self.board, self.turn)
        if moves:
            move = random.choice(moves)
            place_piece(self.board, move[0], move[1], self.turn)
            self.last_placed = (move[0], move[1])
            self.animate_place(move[0], move[1], self.turn)
            self.pop_stars(move[0], move[1])
        self.turn = WHITE if self.turn==BLACK else BLACK
        self.draw_board()
        self.check_game_over()

    def check_game_over(self):
        if not get_valid_moves(self.board, BLACK) and not get_valid_moves(self.board, WHITE):
            b, w = count_pieces(self.board)
            result = "引き分け！"
            if b > w: result = "黒の勝ち！"
            elif w > b: result = "白の勝ち！"
            messagebox.showinfo("ゲーム終了", f"黒: {b} / 白: {w}\n{result}")
            self.root.destroy()

if __name__ == "__main__":
    root = tk.Tk()
    game = OthelloGame(root)
    root.mainloop()
