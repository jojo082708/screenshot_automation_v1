import tkinter as tk
from tkinter import ttk, scrolledtext, filedialog, messagebox, simpledialog
import threading
import os
import time
import json
import pyautogui
from PIL import Image
import keyboard
import pyperclip
from datetime import datetime

BG, PANEL, CARD, ACCENT, DIM, FG, FG2 = "#0e0e14", "#15151f", "#1c1c2a", "#39d98a", "#55556a", "#dde1ef", "#9090aa"
BTN_RUN = "#1a4d35"
BTN_STOP = "#4d1a1a"

WORKFLOW_FILE = "workflow.json"
MAX_STEPS = 50


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("🚀 進階自動化工作流 v5.0")
        self.geometry("860x720")
        self.configure(bg=BG)
        self.steps = []
        self._running = False
        self._item_ids_snapshot = []

        self._build_ui()
        self._bind_hotkeys()
        self._load_workflow_on_start()

    # ── UI ────────────────────────────────────────────────────────────────────

    def _build_ui(self):
        hdr = tk.Frame(self, bg=PANEL, height=50)
        hdr.pack(fill="x")
        tk.Label(hdr, text="🚀 v5.0: 截圖辨識自動化流程", bg=PANEL, fg=ACCENT,
                 font=("Helvetica Neue", 13, "bold")).pack(side="left", padx=20, pady=10)

        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=10, pady=10)

        self._build_params(body)
        self._build_tree(body)
        self._build_step_buttons(body)
        self._build_run_controls(body)
        self._build_log(body)

    def _build_params(self, parent):
        ctrl = tk.Frame(parent, bg=BG)
        ctrl.pack(fill="x", pady=(0, 8))

        def labeled_entry(label, var, width=5, color=FG):
            tk.Label(ctrl, text=label, bg=BG, fg=color).pack(side="left")
            tk.Entry(ctrl, textvariable=var, width=width, bg=CARD, fg=FG,
                     insertbackground=FG, relief="flat").pack(side="left", padx=(2, 10))

        self.var_conf = tk.DoubleVar(value=0.85)
        self.var_timeout = tk.IntVar(value=5)
        self.var_delay = tk.DoubleVar(value=1.0)
        self.var_loops = tk.IntVar(value=1)

        labeled_entry("相似度:", self.var_conf, width=4)
        labeled_entry("超時(秒):", self.var_timeout, width=4)
        labeled_entry("間隔(秒):", self.var_delay, width=4)
        labeled_entry("迴圈次數:", self.var_loops, width=4, color="#ff8c42")

        self.var_on_fail = tk.StringVar(value="abort")
        tk.Label(ctrl, text="失敗時:", bg=BG, fg=FG).pack(side="left")
        tk.OptionMenu(ctrl, self.var_on_fail, "abort", "skip").configure(
            bg=CARD, fg=FG, activebackground=CARD, activeforeground=ACCENT,
            relief="flat", highlightthickness=0, width=4
        )
        # OptionMenu packs itself via pack after configure; rebuild properly
        om = tk.OptionMenu(ctrl, self.var_on_fail, "abort", "skip")
        om.config(bg=CARD, fg=FG, activebackground=CARD, activeforeground=ACCENT,
                  relief="flat", highlightthickness=0, width=4)
        om["menu"].config(bg=CARD, fg=FG)
        om.pack(side="left", padx=(2, 10))

    def _build_tree(self, parent):
        cols = ("ID", "Path", "Text", "OffsetX", "OffsetY", "Status")
        headers = [("ID", 36, True), ("Path", 260, False), ("Text", 130, True),
                   ("OffsetX", 55, True), ("OffsetY", 55, True), ("Status", 85, True)]

        frame = tk.Frame(parent, bg=CARD)
        frame.pack(fill="x", pady=(0, 6))

        style = ttk.Style()
        style.theme_use("default")
        style.configure("Dark.Treeview", background=CARD, foreground=FG,
                         fieldbackground=CARD, rowheight=22)
        style.configure("Dark.Treeview.Heading", background=PANEL, foreground=FG2)
        style.map("Dark.Treeview", background=[("selected", "#2a2a40")])

        self.tree = ttk.Treeview(frame, columns=cols, show="headings",
                                 height=7, style="Dark.Treeview")
        for col, w, center in headers:
            self.tree.heading(col, text=col if col != "Path" else "圖片路徑")
            self.tree.column(col, width=w, anchor="center" if center else "w")

        vsb = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="x", expand=True, padx=5, pady=5)
        vsb.pack(side="right", fill="y", pady=5)

    def _build_step_buttons(self, parent):
        box = tk.Frame(parent, bg=BG)
        box.pack(fill="x", pady=(0, 6))

        def btn(text, cmd, side="left", pad=0):
            b = tk.Button(box, text=text, command=cmd, bg=CARD, fg=FG,
                          relief="flat", padx=8, activebackground=DIM)
            b.pack(side=side, padx=pad)
            return b

        self._btn_add    = btn("＋ 加入圖片步驟", self._add_step)
        self._btn_edit   = btn("✏️ 設定文字/偏移", self._edit_step, pad=(5, 0))
        self._btn_up     = btn("▲ 上移", self._move_up, pad=(5, 0))
        self._btn_down   = btn("▼ 下移", self._move_down)
        self._btn_remove = btn("－ 刪除選取", self._remove_step, pad=(5, 0))
        self._btn_clear  = btn("🗑 清空", self._clear_steps, pad=(5, 0))

        # 儲存 / 載入放右側
        tk.Button(box, text="💾 儲存流程", command=self._save_workflow,
                  bg=CARD, fg=FG2, relief="flat", padx=8).pack(side="right")
        tk.Button(box, text="📂 載入流程", command=self._load_workflow,
                  bg=CARD, fg=FG2, relief="flat", padx=8, padx2=5).pack(side="right")

        self._step_buttons = [self._btn_add, self._btn_edit, self._btn_up,
                              self._btn_down, self._btn_remove, self._btn_clear]

    def _build_run_controls(self, parent):
        bar = tk.Frame(parent, bg=BG)
        bar.pack(fill="x", pady=(0, 6))

        self._btn_start = tk.Button(bar, text="▶  開始執行  (F8)",
                                    command=self._start_workflow,
                                    bg=BTN_RUN, fg=ACCENT, relief="flat",
                                    font=("Arial", 10, "bold"), padx=16, pady=4)
        self._btn_start.pack(side="left")

        self._btn_stop = tk.Button(bar, text="■  停止  (F9)",
                                   command=self._stop_workflow,
                                   bg=BTN_STOP, fg="#ff4f6e", relief="flat",
                                   font=("Arial", 10, "bold"), padx=16, pady=4,
                                   state="disabled")
        self._btn_stop.pack(side="left", padx=(8, 0))

        self._progress_label = tk.Label(bar, text="", bg=BG, fg=FG2, font=("Arial", 9))
        self._progress_label.pack(side="left", padx=16)

        tk.Label(bar, text="【F8】開始 | 【F9】停止", bg=BG, fg=DIM,
                 font=("Arial", 9)).pack(side="right")

    def _build_log(self, parent):
        self.log_area = scrolledtext.ScrolledText(
            parent, bg="#09090f", fg="#c0c0d8", relief="flat", height=10,
            font=("Consolas", 9), insertbackground=FG)
        self.log_area.pack(fill="both", expand=True)

    # ── Hotkeys ───────────────────────────────────────────────────────────────

    def _bind_hotkeys(self):
        keyboard.add_hotkey('f8', lambda: self.after(0, self._start_workflow))
        keyboard.add_hotkey('f9', lambda: self.after(0, self._stop_workflow))

    # ── Step management ───────────────────────────────────────────────────────

    def _add_step(self):
        if len(self.steps) >= MAX_STEPS:
            messagebox.showwarning("上限", f"步驟數量上限為 {MAX_STEPS} 筆。")
            return
        paths = filedialog.askopenfilenames(filetypes=[("圖片檔案", "*.png *.jpg *.jpeg")])
        for p in paths:
            if len(self.steps) >= MAX_STEPS:
                break
            step_data = {"path": p, "text": "", "offset_x": 0, "offset_y": 0}
            self.steps.append(step_data)
            self.tree.insert("", "end", values=(
                len(self.steps), os.path.basename(p), "", "0", "0", "待命"))

    def _edit_step(self):
        selected = self.tree.selection()
        if not selected:
            return
        item = selected[0]
        idx = self.tree.index(item)
        current = self.steps[idx]

        text = simpledialog.askstring(
            "輸入文字",
            "點擊圖片後要輸入什麼文字？\n(留空代表純點擊，取消代表不修改文字)",
            initialvalue=current["text"], parent=self)
        if text is None:
            return

        ox = simpledialog.askinteger(
            "X 座標偏移",
            "點擊時 X 座標偏移量（正數向右，負數向左）",
            initialvalue=current["offset_x"], parent=self)
        if ox is None:
            return

        oy = simpledialog.askinteger(
            "Y 座標偏移",
            "點擊時 Y 座標偏移量（正數向下，負數向上）",
            initialvalue=current["offset_y"], parent=self)
        if oy is None:
            return

        self.steps[idx].update({"text": text, "offset_x": ox, "offset_y": oy})
        val = list(self.tree.item(item, "values"))
        val[2], val[3], val[4] = text, str(ox), str(oy)
        self.tree.item(item, values=val)

    def _remove_step(self):
        selected = self.tree.selection()
        if not selected:
            return
        # 從大到小排序後刪除，避免索引位移
        indices = sorted([self.tree.index(item) for item in selected], reverse=True)
        for idx in indices:
            del self.steps[idx]
        for item in selected:
            self.tree.delete(item)
        self._refresh_list_ids()

    def _clear_steps(self):
        if self.steps and not messagebox.askyesno("確認", "確定要清空所有步驟？"):
            return
        self.steps.clear()
        for item in self.tree.get_children():
            self.tree.delete(item)

    def _move_up(self):
        selected = self.tree.selection()
        if not selected:
            return
        item = selected[0]
        idx = self.tree.index(item)
        if idx == 0:
            return
        self.steps[idx], self.steps[idx - 1] = self.steps[idx - 1], self.steps[idx]
        self.tree.move(item, "", idx - 1)
        self._refresh_list_ids()
        self.tree.selection_set(item)

    def _move_down(self):
        selected = self.tree.selection()
        if not selected:
            return
        item = selected[0]
        idx = self.tree.index(item)
        if idx >= len(self.steps) - 1:
            return
        self.steps[idx], self.steps[idx + 1] = self.steps[idx + 1], self.steps[idx]
        self.tree.move(item, "", idx + 1)
        self._refresh_list_ids()
        self.tree.selection_set(item)

    def _refresh_list_ids(self):
        for i, item in enumerate(self.tree.get_children()):
            val = list(self.tree.item(item, "values"))
            val[0] = i + 1
            self.tree.item(item, values=val)

    # ── Save / Load ───────────────────────────────────────────────────────────

    def _save_workflow(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON 流程檔", "*.json")],
            initialfile=WORKFLOW_FILE)
        if not path:
            return
        data = {
            "params": {
                "confidence": self.var_conf.get(),
                "timeout": self.var_timeout.get(),
                "delay": self.var_delay.get(),
                "loops": self.var_loops.get(),
                "on_fail": self.var_on_fail.get(),
            },
            "steps": self.steps
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        self._log(f"💾 流程已儲存：{os.path.basename(path)}")

    def _load_workflow(self, path=None):
        if path is None:
            path = filedialog.askopenfilename(filetypes=[("JSON 流程檔", "*.json")])
        if not path or not os.path.exists(path):
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            messagebox.showerror("載入失敗", str(e))
            return

        params = data.get("params", {})
        self.var_conf.set(params.get("confidence", 0.85))
        self.var_timeout.set(params.get("timeout", 5))
        self.var_delay.set(params.get("delay", 1.0))
        self.var_loops.set(params.get("loops", 1))
        self.var_on_fail.set(params.get("on_fail", "abort"))

        self.steps.clear()
        for item in self.tree.get_children():
            self.tree.delete(item)

        for s in data.get("steps", []):
            s.setdefault("offset_y", 0)
            self.steps.append(s)
            self.tree.insert("", "end", values=(
                len(self.steps), os.path.basename(s["path"]),
                s["text"], str(s["offset_x"]), str(s["offset_y"]), "待命"))

        self._log(f"📂 流程已載入：{os.path.basename(path)}（{len(self.steps)} 個步驟）")

    def _load_workflow_on_start(self):
        if os.path.exists(WORKFLOW_FILE):
            self._load_workflow(WORKFLOW_FILE)

    # ── Workflow execution ────────────────────────────────────────────────────

    def _start_workflow(self):
        if self._running:
            return
        if not self.steps:
            messagebox.showinfo("提示", "請先加入至少一個步驟。")
            return
        self._running = True
        self._item_ids_snapshot = list(self.tree.get_children())  # 主執行緒快照
        self._set_ui_running(True)
        self.iconify()
        threading.Thread(target=self._workflow_thread, daemon=True).start()

    def _stop_workflow(self):
        if self._running:
            self._running = False
            self._log("🛑 已接收停止指令，中斷中...")

    def _workflow_thread(self):
        total_loops = self.var_loops.get()
        on_fail = self.var_on_fail.get()

        for current_loop in range(1, total_loops + 1):
            if not self._running:
                break
            self._log(f"\n🔄 迴圈 {current_loop} / {total_loops} 開始")
            self._set_progress(f"迴圈 {current_loop}/{total_loops}")

            for item_id in self._item_ids_snapshot:
                self._update_status(item_id, "待命")

            for i, step_data in enumerate(self.steps):
                if not self._running:
                    break
                item_id = self._item_ids_snapshot[i]
                success = self._execute_step(i, step_data, item_id)

                if not success and self._running:
                    if on_fail == "abort":
                        self._log(f"❌ 步驟 {i+1} 失敗，中斷目前迴圈。")
                        break
                    else:
                        self._log(f"⚠️ 步驟 {i+1} 失敗，跳過繼續執行。")

        self._running = False
        pyperclip.copy("")  # 清空剪貼簿
        self._log("🏁 所有任務結束。")
        self.after(0, self._set_progress, "")
        self.after(0, self._set_ui_running, False)
        self.after(500, self.deiconify)

    def _execute_step(self, i: int, step_data: dict, item_id: str) -> bool:
        path = step_data["path"]
        text_to_type = step_data["text"]
        offset_x = step_data["offset_x"]
        offset_y = step_data.get("offset_y", 0)

        if not os.path.exists(path):
            self._log(f"  ❌ 步驟 {i+1}：找不到圖片檔案 → {path}")
            self._update_status(item_id, "❌ 圖片遺失")
            return False

        self._update_status(item_id, "🔍 尋找中...")
        start_time = time.time()

        while time.time() - start_time < self.var_timeout.get():
            if not self._running:
                return False
            try:
                with Image.open(path) as img:
                    loc = pyautogui.locateOnScreen(img, confidence=self.var_conf.get())

                if loc:
                    center = pyautogui.center(loc)
                    tx, ty = center.x + offset_x, center.y + offset_y
                    pyautogui.click(tx, ty)
                    self._log(f"  ✅ 步驟 {i+1} 點擊 (X={tx}, Y={ty})")

                    if text_to_type:
                        pyperclip.copy(text_to_type)
                        time.sleep(0.2)
                        pyautogui.hotkey('ctrl', 'v')
                        self._log(f"  ⌨️  輸入文字: {text_to_type}")

                    self._update_status(item_id, "✅ 成功")
                    time.sleep(self.var_delay.get())
                    return True

            except pyautogui.ImageNotFoundException:
                pass
            except Exception as e:
                self._log(f"  ⚠️  步驟 {i+1} 錯誤: {e}")
                self._update_status(item_id, "❌ 錯誤")
                return False

            time.sleep(0.5)

        self._log(f"  ⏰ 步驟 {i+1} 超時（{self.var_timeout.get()} 秒）")
        self._update_status(item_id, "❌ 超時")
        return False

    # ── UI helpers ────────────────────────────────────────────────────────────

    def _set_ui_running(self, running: bool):
        step_state = "disabled" if running else "normal"
        start_state = "disabled" if running else "normal"
        stop_state = "normal" if running else "disabled"
        for b in self._step_buttons:
            b.config(state=step_state)
        self._btn_start.config(state=start_state)
        self._btn_stop.config(state=stop_state)

    def _set_progress(self, text: str):
        self._progress_label.config(text=text)

    def _update_status(self, item_id, txt):
        self.after(0, self._do_update_status, item_id, txt)

    def _do_update_status(self, item_id, txt):
        try:
            val = list(self.tree.item(item_id, "values"))
            val[5] = txt
            self.tree.item(item_id, values=val)
        except tk.TclError:
            pass

    def _log(self, msg: str):
        ts = datetime.now().strftime("%H:%M:%S")
        self.after(0, self._do_log, ts, msg)

    def _do_log(self, ts: str, msg: str):
        self.log_area.insert("end", f"[{ts}] {msg}\n")
        self.log_area.see("end")


if __name__ == "__main__":
    app = App()
    app.mainloop()
