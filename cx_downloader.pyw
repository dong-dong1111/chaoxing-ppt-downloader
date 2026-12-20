# -*- coding: utf-8 -*-
"""
学习通 PPT 下载器（图形界面版）
双击「一键下载PPT.bat」启动；界面里粘贴章节网址，点「开始下载」即可。
"""
import contextlib
import json
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk

# 打包成 exe 后 __file__ 指向临时解压目录，配置/下载目录应跟着 exe 走
if getattr(sys, "frozen", False):
    BASE = Path(sys.executable).resolve().parent
else:
    BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
import chaoxing_ppt as cx  # noqa: E402

CONFIG = BASE / ".cx_config.json"
DEFAULT_OUT = BASE / "downloads"


class QueueWriter:
    def __init__(self, q):
        self.q = q

    def write(self, s):
        if s:
            self.q.put(s)

    def flush(self):
        pass


class App:
    def __init__(self, root):
        self.root = root
        root.title("学习通 PPT 一键下载器")
        root.geometry("800x640")
        root.minsize(720, 560)

        self.q = queue.Queue()
        self.worker = None
        self.cfg = self.load_cfg()

        pad = {"padx": 10, "pady": 4}
        frm = ttk.Frame(root)
        frm.pack(fill="both", expand=True)

        # ---- 说明 ----
        tip = ("用法：1) 复制学习通章节网址，粘贴到下面（一行一个）   "
               "2) 点「开始下载」  文件会保存到下方目录")
        ttk.Label(frm, text=tip, foreground="#444", wraplength=740).pack(anchor="w", **pad)

        # ---- URL ----
        head = ttk.Frame(frm)
        head.pack(fill="x", **pad)
        ttk.Label(head, text="章节网址：").pack(side="left")
        ttk.Button(head, text="从剪贴板读取", command=self.paste_clip).pack(side="left", padx=6)
        ttk.Button(head, text="清空", command=self.clear_urls).pack(side="left")

        self.txt_url = tk.Text(frm, height=4, wrap="char", font=("Consolas", 10))
        self.txt_url.pack(fill="x", **pad)
        self.txt_url.insert("1.0", self.url_from_clipboard())
        self.txt_url.bind("<Control-a>", self._select_all)

        # ---- Cookie ----
        ck = ttk.Frame(frm)
        ck.pack(fill="x", **pad)
        ttk.Label(ck, text="登录 Cookie：").pack(side="left")
        self.var_cookie = tk.StringVar(value=self.cfg.get("cookie", ""))
        self.ent_cookie = ttk.Entry(ck, textvariable=self.var_cookie, show="•")
        self.ent_cookie.pack(side="left", fill="x", expand=True, padx=4)
        self.var_show = tk.BooleanVar(value=False)
        ttk.Checkbutton(ck, text="显示", variable=self.var_show,
                        command=self.toggle_cookie).pack(side="left")
        ttk.Button(ck, text="从浏览器读取", command=self.read_browser).pack(side="left", padx=4)

        ck_tip = ttk.Label(frm, foreground="#666", wraplength=740,
                           text="Cookie 可留空：点「从浏览器读取」自动获取（读取时需临时关闭 Edge/Chrome；也可按 F12 复制粘贴，只保存在本机）")
        ck_tip.pack(anchor="w", padx=10)

        # ---- 输出目录 ----
        od = ttk.Frame(frm)
        od.pack(fill="x", **pad)
        ttk.Label(od, text="保存到：").pack(side="left")
        self.var_out = tk.StringVar(value=self.cfg.get("out", str(DEFAULT_OUT)))
        ttk.Entry(od, textvariable=self.var_out).pack(side="left", fill="x", expand=True, padx=4)
        ttk.Button(od, text="浏览…", command=self.choose_dir).pack(side="left")
        ttk.Button(od, text="打开目录", command=self.open_dir).pack(side="left", padx=4)

        # ---- 按钮 ----
        bt = ttk.Frame(frm)
        bt.pack(fill="x", **pad)
        self.btn_start = tk.Button(bt, text="开始下载", bg="#d33", fg="white",
                                   activebackground="#b22", activeforeground="white",
                                   font=("Microsoft YaHei", 11, "bold"), height=1, padx=18,
                                   command=self.start)
        self.btn_start.pack(side="left")
        self.var_status = tk.StringVar(value="就绪")
        ttk.Label(bt, textvariable=self.var_status, foreground="#333").pack(side="left", padx=12)

        # ---- 日志 ----
        self.log = scrolledtext.ScrolledText(frm, height=14, wrap="word",
                                             font=("Consolas", 10), state="disabled")
        self.log.pack(fill="both", expand=True, **pad)

        root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(100, self.poll)

    # ---------- helpers ----------
    def _select_all(self, e):
        e.widget.tag_add("sel", "1.0", "end-1c")
        return "break"

    def load_cfg(self):
        try:
            return json.loads(CONFIG.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def save_cfg(self):
        try:
            CONFIG.write_text(json.dumps(self.cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    @staticmethod
    def is_chapter_url(line):
        low = line.lower()
        if "chaoxing.com" not in low or "http" not in low:
            return False
        return any(k in low for k in ("knowledgeid", "chapterid", "/knowledge/", "studentstudy", "mooc2=1"))

    def url_from_clipboard(self):
        try:
            s = self.root.clipboard_get()
            return s if self.is_chapter_url(s) else ""
        except Exception:
            return ""

    def paste_clip(self):
        try:
            s = self.root.clipboard_get()
        except Exception:
            s = ""
        lines = [ln.strip() for ln in s.splitlines()
                 if "http" in ln and self.is_chapter_url(ln)]
        if not lines:
            messagebox.showinfo("提示", "剪贴板里没有学习通章节网址（网址里应带 knowledgeid 或 /knowledge/）")
            return
        self.txt_url.delete("1.0", "end")
        self.txt_url.insert("1.0", "\n".join(lines))

    def clear_urls(self):
        self.txt_url.delete("1.0", "end")

    def toggle_cookie(self):
        self.ent_cookie.config(show="" if self.var_show.get() else "•")

    # ---------- 浏览器 Cookie ----------
    @staticmethod
    def close_browsers():
        """Edge / Chrome 运行时会把 Cookie 库锁住，需要先关掉才能读。"""
        for img in ("msedge.exe", "chrome.exe"):
            try:
                subprocess.run(["taskkill", "/F", "/T", "/IM", img],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except Exception:
                pass

    def _set_cookie(self, ck):
        s = "; ".join(f"{k}={v}" for k, v in ck.items())
        self.root.after(0, lambda: self.var_cookie.set(s))
        self.root.after(0, lambda: self.append_log(f"[✔] 已读取 Cookie（{len(ck)} 个），可直接开始下载\n"))
        self.root.after(0, lambda: self.var_status.set("Cookie 已就绪"))

    def read_browser(self):
        self.append_log("[i] 正在尝试读取浏览器里的学习通登录态…\n")
        self.var_status.set("读取 Cookie 中…")
        self.root.update_idletasks()

        def job():
            with contextlib.redirect_stdout(QueueWriter(self.q)):
                ck = cx.load_cookies_from_browser("auto")
            if ck:
                self._set_cookie(ck)
            else:
                self.root.after(0, self._offer_close_browser)

        threading.Thread(target=job, daemon=True).start()

    def _offer_close_browser(self):
        self.var_status.set("读取失败")
        if self.worker and self.worker.is_alive():
            return
        yes = messagebox.askyesno(
            "需要关闭浏览器",
            "没读到 Cookie：Edge / Chrome 正在运行，Windows 会把 Cookie 数据库锁住。\n\n"
            "是否自动关闭 Edge / Chrome 后再读取一次？\n"
            "（未提交的网页内容请先保存；重新打开浏览器后标签页通常会自动恢复）")
        if not yes:
            self.append_log("[i] 已取消。也可以手动粘贴 Cookie：在浏览器按 F12 → 网络(Network) → "
                            "刷新页面 → 点任一请求 → 复制 Cookie 请求头的值，粘贴到上面输入框。\n")
            return
        self.append_log("[i] 正在关闭 Edge / Chrome …\n")
        self.var_status.set("关闭浏览器中…")

        def job():
            self.close_browsers()
            ck = None
            for _ in range(12):
                time.sleep(0.5)
                with contextlib.redirect_stdout(QueueWriter(self.q)):
                    ck = cx.load_cookies_from_browser("auto")
                if ck:
                    break
            if ck:
                self._set_cookie(ck)
            else:
                self.root.after(0, lambda: self.append_log(
                    "[✘] 仍然读取失败，请手动粘贴 Cookie（F12 → 网络 → 复制 Cookie 请求头的值）\n"))
                self.root.after(0, lambda: self.var_status.set("需要手动填 Cookie"))

        threading.Thread(target=job, daemon=True).start()

    def choose_dir(self):
        d = filedialog.askdirectory(initialdir=self.var_out.get() or str(BASE))
        if d:
            self.var_out.set(d)

    def open_dir(self):
        d = Path(self.var_out.get().strip() or DEFAULT_OUT)
        d.mkdir(parents=True, exist_ok=True)
        os.startfile(str(d))  # noqa: 仅 Windows

    def append_log(self, s):
        self.log.configure(state="normal")
        self.log.insert("end", s)
        self.log.see("end")
        self.log.configure(state="disabled")

    def poll(self):
        try:
            while True:
                s = self.q.get_nowait()
                self.append_log(s)
                # 从输出里粗略更新状态
                self.var_status.set(s.strip()[:40])
        except queue.Empty:
            pass
        self.root.after(100, self.poll)

    # ---------- 下载 ----------
    def start(self):
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("提示", "任务还在进行中，请稍等")
            return
        urls = [ln.strip() for ln in self.txt_url.get("1.0", "end").splitlines()
                if "http" in ln]
        if not urls:
            messagebox.showwarning("提示", "请先在文本框里粘贴章节网址")
            return
        out = self.var_out.get().strip() or str(DEFAULT_OUT)
        cookie = self.var_cookie.get().strip()

        self.cfg["cookie"] = cookie
        self.cfg["out"] = out
        self.save_cfg()

        self.btn_start.config(state="disabled")
        self.var_status.set("开始…")
        self.append_log("\n" + "=" * 60 + "\n")
        self.worker = threading.Thread(target=self.work, args=(urls, cookie, out), daemon=True)
        self.worker.start()

    def work(self, urls, cookie, out):
        qw = QueueWriter(self.q)
        try:
            with contextlib.redirect_stdout(qw):
                cx.ARGS = SimpleNamespace(force=False)
                sess = cx.requests.Session()
                if cookie:
                    sess.cookies.update(cx.parse_cookie_arg(cookie))
                else:
                    ck = cx.load_cookies_from_browser("auto")
                    if not ck:
                        print("[✘] 没有 Cookie：点「从浏览器读取」，或手填 Cookie 后再试")
                        return
                    sess.cookies.update(ck)

                ok = fail = 0
                for i, u in enumerate(urls, 1):
                    print(f"\n[{i}/{len(urls)}] ------------------------------------")
                    if cx.handle_cards_url(sess, u, out):
                        ok += 1
                    else:
                        fail += 1
                print(f"\n全部完成：成功 {ok} 个，失败 {fail} 个。文件在：{Path(out).resolve()}")
                if ok:
                    print("提示：文件名已按网页里的课件名自动命名。")
        except Exception as e:
            print(f"[✘] 出错：{type(e).__name__}: {e}")
        finally:
            self.root.after(0, lambda: self.btn_start.config(state="normal"))
            self.root.after(0, lambda: self.var_status.set("完成"))

    def on_close(self):
        self.cfg["cookie"] = self.var_cookie.get().strip()
        self.cfg["out"] = self.var_out.get().strip()
        self.save_cfg()
        self.root.destroy()


def main():
    root = tk.Tk()
    try:
        root.tk.call("tk", "scaling", 1.25)
    except Exception:
        pass
    # 用默认样式
    style = ttk.Style()
    try:
        style.theme_use("vista")
    except Exception:
        pass
    App(root)
    root.mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        (BASE / "cx_crash.log").write_text(traceback.format_exc(), encoding="utf-8")
        try:
            from tkinter import messagebox
            messagebox.showerror("启动失败", "程序启动出错，详情见脚本同目录 cx_crash.log\n\n"
                                 + traceback.format_exc()[-600:])
        except Exception:
            pass
