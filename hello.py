import customtkinter as ctk
from PIL import Image
import os
import threading
import math

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

app = ctk.CTk()
app.title("图片尺寸批量修改")
app.geometry("480x620")
app.resizable(False, False)

folder_path = ctk.StringVar()
mode = ctk.StringVar(value="固定尺寸")

title = ctk.CTkLabel(app, text="🖼 图片批量调整尺寸", font=ctk.CTkFont(size=22, weight="bold"))
title.pack(pady=24)

# 选择文件夹
def select_folder():
    import tkinter.filedialog as fd
    path = fd.askdirectory()
    if path:
        folder_path.set(path)

folder_frame = ctk.CTkFrame(app, fg_color="transparent")
folder_frame.pack(padx=30, fill="x")
ctk.CTkLabel(folder_frame, text="图片文件夹", font=ctk.CTkFont(size=13)).pack(anchor="w")
folder_row = ctk.CTkFrame(folder_frame, fg_color="transparent")
folder_row.pack(fill="x", pady=5)
ctk.CTkEntry(folder_row, textvariable=folder_path, placeholder_text="选择包含图片的文件夹").pack(side="left", fill="x", expand=True)
ctk.CTkButton(folder_row, text="选择", width=60, command=select_folder).pack(side="left", padx=(8,0))

# 模式选择
mode_frame = ctk.CTkFrame(app, fg_color="transparent")
mode_frame.pack(padx=30, fill="x", pady=(16,0))
ctk.CTkLabel(mode_frame, text="调整模式", font=ctk.CTkFont(size=13)).pack(anchor="w")
mode_menu = ctk.CTkOptionMenu(mode_frame, values=["固定尺寸", "按宽度等比缩放", "自定义"], variable=mode, width=200)
mode_menu.pack(anchor="w", pady=5)

# 尺寸选项
size_frame = ctk.CTkFrame(app, fg_color="transparent")
size_frame.pack(padx=30, fill="x", pady=(8,0))

sizes = ["1920 × 1080", "1280 × 720", "960 × 540", "800 × 600"]
selected_size = ctk.StringVar(value=sizes[0])
size_menu = ctk.CTkOptionMenu(size_frame, values=sizes, variable=selected_size, width=200)
size_menu.pack(anchor="w")

custom_frame = ctk.CTkFrame(app, fg_color="transparent")
custom_frame.pack(padx=30, fill="x", pady=(8,0))
custom_w = ctk.CTkEntry(custom_frame, placeholder_text="宽度", width=100)
custom_w.pack(side="left")
ctk.CTkLabel(custom_frame, text=" × ").pack(side="left")
custom_h = ctk.CTkEntry(custom_frame, placeholder_text="高度", width=100)
custom_h.pack(side="left")

# 吃豆人画布
canvas = ctk.CTkCanvas(app, width=260, height=80, bg="#1a1a2e", highlightthickness=0)
canvas.pack(pady=16)

status = ctk.CTkLabel(app, text="", font=ctk.CTkFont(size=13), text_color="#888888")
status.pack()

pacman_angle = [0]
pacman_dir = [1]
anim_running = [False]
anim_id = [None]

def draw_pacman(progress):
    canvas.delete("all")
    cx, cy, r = 40, 40, 28

    # 吃豆人嘴巴角度 = 进度，0%嘴全闭，100%嘴全开再回来（动态咀嚼）
    bite = pacman_angle[0]
    start = bite
    extent = 360 - bite * 2

    # 身体
    canvas.create_arc(cx-r, cy-r, cx+r, cy+r,
                      start=start, extent=extent,
                      fill="#FFD700", outline="#FFD700")

    # 眼睛
    canvas.create_oval(cx+8, cy-22, cx+14, cy-16, fill="#1a1a2e", outline="")

    # 进度条背景
    bar_x, bar_y, bar_w, bar_h = 85, 30, 160, 16
    canvas.create_rectangle(bar_x, bar_y, bar_x+bar_w, bar_y+bar_h,
                            fill="#333355", outline="", width=0)
    # 进度条填充
    fill_w = int(bar_w * progress)
    if fill_w > 0:
        canvas.create_rectangle(bar_x, bar_y, bar_x+fill_w, bar_y+bar_h,
                                fill="#4FC3F7", outline="", width=0)

    # 进度文字
    canvas.create_text(bar_x + bar_w//2, bar_y + bar_h//2,
                      text=f"{int(progress*100)}%",
                      fill="white", font=("Arial", 10, "bold"))

    # 小豆子
    for i in range(5):
        dot_x = 90 + i * 30
        if dot_x > 85 + fill_w:
            canvas.create_oval(dot_x, cy-4, dot_x+8, cy+4, fill="#FFD700", outline="")

def animate_pacman(progress):
    if not anim_running[0]:
        return
    pacman_angle[0] += 6 * pacman_dir[0]
    if pacman_angle[0] >= 35:
        pacman_dir[0] = -1
    elif pacman_angle[0] <= 0:
        pacman_dir[0] = 1
    draw_pacman(progress)
    anim_id[0] = app.after(50, lambda: animate_pacman(progress))

def process_images():
    folder = folder_path.get()
    if not folder:
        status.configure(text="⚠️ 请先选择文件夹", text_color="#FF6B6B")
        return

    m = mode.get()
    if m == "固定尺寸":
        parts = selected_size.get().replace(" ", "").split("×")
        w, h = int(parts[0]), int(parts[1])
        keep_ratio = False
    elif m == "按宽度等比缩放":
        try:
            w = int(custom_w.get())
        except:
            status.configure(text="⚠️ 请输入宽度", text_color="#FF6B6B")
            return
        h = None
        keep_ratio = True
    else:
        try:
            w, h = int(custom_w.get()), int(custom_h.get())
            keep_ratio = False
        except:
            status.configure(text="⚠️ 请输入正确尺寸", text_color="#FF6B6B")
            return

    files = [f for f in os.listdir(folder)
             if f.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))]
    total = len(files)
    if total == 0:
        status.configure(text="⚠️ 文件夹里没有图片", text_color="#FF6B6B")
        return

    anim_running[0] = True
    btn.configure(state="disabled")
    status.configure(text="处理中...", text_color="#888888")

    def run():
        for i, filename in enumerate(files):
            filepath = os.path.join(folder, filename)
            img = Image.open(filepath)
            if keep_ratio:
                ratio = w / img.width
                new_h = int(img.height * ratio)
                img = img.resize((w, new_h), Image.LANCZOS)
            else:
                img = img.resize((w, h), Image.LANCZOS)
            img.save(filepath)
            progress = (i + 1) / total
            app.after(0, lambda p=progress: draw_pacman(p))

        anim_running[0] = False
        app.after(0, lambda: status.configure(
            text=f"✅ 完成！共处理 {total} 张图片", text_color="#4CD964"))
        app.after(0, lambda: btn.configure(state="normal"))

    t = threading.Thread(target=run)
    t.start()
    animate_pacman(0)

btn = ctk.CTkButton(
    app, text="开始处理",
    font=ctk.CTkFont(size=15, weight="bold"),
    height=45, corner_radius=12,
    command=process_images
)
btn.pack(padx=30, fill="x", pady=12)

draw_pacman(0)
app.mainloop()