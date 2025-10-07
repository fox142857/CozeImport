import os
import threading
import time
import glob
import queue
import logging
from dataclasses import dataclass
from typing import List, Optional

import tkinter as tk
from tkinter import ttk, filedialog, messagebox

# Selenium
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager

# ================== 可调整参数 ==================
DEFAULT_START_URL = ""  # 你的资源库URL
FILE_PATTERNS = ["*.zip"]
WAIT_SEC = 20
IMPORT_TIMEOUT = 90
RETRY_PER_FILE = 1

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LOG_DIR = os.path.join(ROOT_DIR, "logs")
os.makedirs(LOG_DIR, exist_ok=True)
LOG_PATH = os.path.join(LOG_DIR, "app.log")
# =================================================


@dataclass
class FileItem:
    path: str
    name: str
    status: str = "pending"
    attempts: int = 0
    msg: str = ""


def guess_user_data_dir() -> str:
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or ""
        return os.path.join(base, "Google", "Chrome", "User Data")
    home = os.path.expanduser("~")
    mac = os.path.join(home, "Library", "Application Support", "Google", "Chrome")
    if os.path.isdir(mac):
        return mac
    return os.path.join(home, ".config", "google-chrome")


class CozeImporter:
    def __init__(self,
                 reuse_profile: bool = False,
                 user_data_dir: Optional[str] = None,
                 profile_directory: str = "Default",
                 logger: Optional[logging.Logger] = None):
        self.driver: Optional[webdriver.Chrome] = None
        self.reuse_profile = reuse_profile
        self.user_data_dir = user_data_dir
        self.profile_directory = profile_directory
        self.logger = logger or logging.getLogger("coze-importer")

    def start(self):
        chrome_opts = webdriver.ChromeOptions()
        chrome_opts.add_argument("--start-maximized")
        chrome_opts.add_argument("--disable-gpu")
        chrome_opts.add_argument("--disable-dev-shm-usage")
        chrome_opts.add_argument("--no-sandbox")
        chrome_opts.add_experimental_option("excludeSwitches", ["enable-logging"])

        # 复用已登录浏览器配置
        if self.reuse_profile and self.user_data_dir:
            chrome_opts.add_argument(f"--user-data-dir={self.user_data_dir}")
            if self.profile_directory:
                chrome_opts.add_argument(f"--profile-directory={self.profile_directory}")
            self.logger.info(f"使用用户数据目录：{self.user_data_dir} | 配置：{self.profile_directory}")

        try:
            self.driver = webdriver.Chrome(
                service=Service(ChromeDriverManager().install()),
                options=chrome_opts
            )
            self.driver.set_page_load_timeout(120)
        except Exception as e:
            raise RuntimeError(
                "启动 Chrome 失败。若启用了“复用已登录浏览器”，请先关闭所有 Chrome 窗口再试；"
                "或把用户数据目录设置为一份复制品。\n原始错误：" + str(e)
            ) from e

    def open_url(self, url: str):
        assert self.driver
        self.driver.get(url)

    def close(self):
        if self.driver:
            try:
                self.driver.quit()
            except Exception:
                pass
            self.driver = None

    # --- 等待封装 ---
    def _wait_click(self, by, locator, timeout=WAIT_SEC):
        el = WebDriverWait(self.driver, timeout).until(
            EC.element_to_be_clickable((by, locator))
        )
        el.click()
        return el

    def _wait_visible(self, by, locator, timeout=WAIT_SEC):
        return WebDriverWait(self.driver, timeout).until(
            EC.visibility_of_element_located((by, locator))
        )

    # --- 页面动作 ---
    def _open_import_dialog(self):
        candidates = [
            (By.CSS_SELECTOR, "button[data-testid='workspace.library.header.import']"),
            (By.XPATH, "//button[.//span[contains(., '导入')]]"),
            (By.XPATH, "//span[contains(@class,'seni-button-content') and contains(.,'导入')]"),
        ]
        last_err = None
        for by, loc in candidates:
            try:
                self._wait_click(by, loc, timeout=WAIT_SEC)
                return
            except Exception as e:
                last_err = e
        raise RuntimeError(f"找不到页面“导入”按钮：{last_err}")

    def _get_file_input(self):
        self._wait_visible(By.XPATH, "//div[contains(@class,'semi-modal') and @role='dialog']")
        candidates = [
            (By.XPATH, "//input[@type='file' and contains(@accept,'.zip')]"),
            (By.CSS_SELECTOR, "input.seni-upload-hidden-input[type='file']"),
            (By.XPATH, "//input[@type='file']"),
        ]
        last_err = None
        for by, loc in candidates:
            try:
                el = self.driver.find_element(by, loc)
                self.driver.execute_script("""
                    const el = arguments[0];
                    el.style.display='block'; el.style.visibility='visible';
                    el.style.opacity=1; el.removeAttribute('hidden');
                """, el)
                return el
            except Exception as e:
                last_err = e
        raise RuntimeError(f"未找到上传 input：{last_err}")

    def _confirm_import(self):
        candidates = [
            (By.XPATH, "//div[contains(@class,'semi-modal')]//button[.//span[contains(.,'导入')]]"),
            (By.CSS_SELECTOR, "div.semi-modal button.semi-button-primary"),
        ]
        last_err = None
        for by, loc in candidates:
            try:
                self._wait_click(by, loc, timeout=WAIT_SEC)
                return
            except Exception as e:
                last_err = e
        raise RuntimeError(f"找不到弹框“导入”确认按钮：{last_err}")

    def _wait_import_done(self, timeout=IMPORT_TIMEOUT):
        end = time.time() + timeout
        while time.time() < end:
            modals = self.driver.find_elements(By.XPATH, "//div[contains(@class,'semi-modal') and @role='dialog']")
            if not modals:
                return
            toasts = self.driver.find_elements(By.XPATH, "//*[contains(.,'全部导入完成') or contains(.,'导入成功')]")
            if toasts:
                return
            time.sleep(0.5)
        return

    def import_zip(self, abs_path: str):
        if not os.path.isfile(abs_path):
            raise FileNotFoundError(abs_path)
        self._open_import_dialog()
        file_input = self._get_file_input()
        file_input.send_keys(abs_path)
        self._confirm_import()
        self._wait_import_done()


class TkQueueHandler(logging.Handler):
    def __init__(self, ui_queue: queue.Queue):
        super().__init__()
        self.ui_queue = ui_queue

    def emit(self, record: logging.LogRecord):
        try:
            msg = self.format(record)
            self.ui_queue.put(("log", msg))
        except Exception:
            pass


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Coze工作流批量导入工具")
        self.geometry("800x600")

        self.importer: Optional[CozeImporter] = None
        self.worker_thread: Optional[threading.Thread] = None
        self.stop_flag = threading.Event()
        self.ui_queue = queue.Queue()

        # logger
        self.logger = logging.getLogger("coze-importer")
        self.logger.setLevel(logging.INFO)
        if self.logger.handlers:
            for h in list(self.logger.handlers):
                self.logger.removeHandler(h)
        sh = logging.StreamHandler()
        fh = logging.FileHandler(LOG_PATH, encoding="utf-8")
        gh = TkQueueHandler(self.ui_queue)
        fmt = logging.Formatter("%(asctime)s | %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
        for h in (sh, fh, gh):
            h.setFormatter(fmt)
            h.setLevel(logging.INFO)
            self.logger.addHandler(h)
        self.logger.propagate = False

        self._build_ui()
        self._ui_poll()

    # ---------- UI ----------
    def _build_ui(self):
        # 顶部设置
        frm_top = ttk.Frame(self, padding=8)
        frm_top.pack(fill="x")

        ttk.Label(frm_top, text="资源库URL:").grid(row=0, column=0, sticky="w")
        self.var_url = tk.StringVar(value=DEFAULT_START_URL)
        ttk.Entry(frm_top, textvariable=self.var_url, width=70).grid(row=0, column=1, sticky="we", padx=6)

        # 复用已登录浏览器
        self.var_reuse_profile = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            frm_top, text="复用已登录浏览器",
            variable=self.var_reuse_profile, command=self._toggle_reuse_options
        ).grid(row=1, column=0, sticky="w", pady=(6, 0))

        self.reuse_frame = ttk.Frame(frm_top)
        self.reuse_frame.grid(row=2, column=0, columnspan=3, sticky="we", pady=(2, 0))

        ttk.Label(self.reuse_frame, text="用户数据目录(user-data-dir):").grid(row=0, column=0, sticky="w")
        self.var_user_data = tk.StringVar(value=guess_user_data_dir())
        self.ent_user_data = ttk.Entry(self.reuse_frame, textvariable=self.var_user_data, width=70)
        self.ent_user_data.grid(row=0, column=1, sticky="we", padx=6)
        self.btn_pick_user_data = ttk.Button(self.reuse_frame, text="选择目录", command=self.choose_user_data_dir)
        self.btn_pick_user_data.grid(row=0, column=2, sticky="w")

        ttk.Label(self.reuse_frame, text="配置(profile-dir):").grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.var_profile_dir = tk.StringVar(value="Default")
        self.ent_profile_dir = ttk.Entry(self.reuse_frame, textvariable=self.var_profile_dir, width=30)
        self.ent_profile_dir.grid(row=1, column=1, sticky="w", padx=6, pady=(4, 0))

        ttk.Button(frm_top, text="选择文件夹", command=self.choose_folder).grid(row=3, column=0, pady=6, sticky="w")
        self.var_folder = tk.StringVar(value="")
        ttk.Entry(frm_top, textvariable=self.var_folder, width=70).grid(row=3, column=1, sticky="we", padx=6)
        ttk.Button(frm_top, text="加载文件", command=self.load_files).grid(row=3, column=2)

        # 进度条
        self.pb = ttk.Progressbar(self, orient="horizontal", mode="determinate")
        self.pb.pack(fill="x", padx=8, pady=(2, 6))

        # 中部：Panedwindow（右侧恒 1/3）
        self.pw = ttk.Panedwindow(self, orient="horizontal")
        self.pw.pack(fill="both", expand=True, padx=8, pady=4)

        left = ttk.Frame(self.pw)
        right = ttk.Frame(self.pw)
        self.pw.add(left)
        self.pw.add(right)

        # 左侧：文件列表
        columns = ("name", "status")
        self.tree = ttk.Treeview(left, columns=columns, show="headings")
        self.tree.heading("name", text="文件名")
        self.tree.heading("status", text="状态")
        self.tree.column("name", anchor="w")
        self.tree.column("status", width=100, anchor="center")
        self.tree.pack(fill="both", expand=True, side="left")

        vsb = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscroll=vsb.set)
        vsb.pack(side="right", fill="y")

        # 右侧：日志
        ttk.Label(right, text="日志（同时写入终端与 logs/app.log）").pack(anchor="w")
        self.txt = tk.Text(right, wrap="word")
        self.txt.pack(fill="both", expand=True)

        # 把分割条固定到 2/3（右侧 1/3）
        self.pw.bind("<Configure>", self._enforce_pane_ratio)

        # 底部按钮
        frm_bottom = ttk.Frame(self, padding=8)
        frm_bottom.pack(fill="x")

        ttk.Button(frm_bottom, text="启动浏览器并打开URL", command=self.start_browser).pack(side="left")
        ttk.Button(frm_bottom, text="已登录，开始导入", command=self.start_import).pack(side="left", padx=6)
        ttk.Button(frm_bottom, text="停止", command=self.stop_import).pack(side="left")
        ttk.Button(frm_bottom, text="关闭浏览器", command=self.close_browser).pack(side="left", padx=6)

        self.var_counter = tk.StringVar(value="0 / 0")
        ttk.Label(frm_bottom, textvariable=self.var_counter).pack(side="right")

        self.files: List[FileItem] = []

        self._toggle_reuse_options()

    # 保持分割条在 2/3（右侧 1/3）
    def _enforce_pane_ratio(self, _evt=None):
        total = self.pw.winfo_width()
        if total > 100:
            target = int(total * 2 / 3)
            try:
                cur = self.pw.sashpos(0)
            except Exception:
                cur = None
            if cur is None or abs(cur - target) > 3:
                self.pw.sashpos(0, target)

    # 复用区域显示/隐藏
    def _toggle_reuse_options(self):
        if self.var_reuse_profile.get():
            self.reuse_frame.grid()
            for w in (self.ent_user_data, self.btn_pick_user_data, self.ent_profile_dir):
                w.configure(state="normal")
        else:
            self.reuse_frame.grid_remove()

    # ---------- helpers ----------
    def choose_folder(self):
        folder = filedialog.askdirectory(title="选择含 zip 的文件夹")
        if folder:
            self.var_folder.set(folder)
            self.load_files()

    def choose_user_data_dir(self):
        d = filedialog.askdirectory(title="选择 Chrome 用户数据目录")
        if d:
            self.var_user_data.set(d)

    def load_files(self):
        folder = self.var_folder.get().strip()
        if not folder or not os.path.isdir(folder):
            messagebox.showwarning("提示", "请选择有效的文件夹。")
            return
        paths = []
        for pat in FILE_PATTERNS:
            paths.extend(glob.glob(os.path.join(folder, pat)))
        paths = [p for p in paths if os.path.isfile(p)]
        paths.sort(key=lambda p: p.lower())
        self.files = [FileItem(path=p, name=os.path.basename(p)) for p in paths]

        for i in self.tree.get_children():
            self.tree.delete(i)
        for item in self.files:
            self.tree.insert("", "end", iid=item.path, values=(item.name, "⏳ 等待"))
        self.pb["value"] = 0
        self.pb["maximum"] = max(1, len(self.files))
        self.var_counter.set(f"0 / {len(self.files)}")
        self.logger.info(f"已加载 {len(self.files)} 个文件。")

    def start_browser(self):
        if self.importer:
            messagebox.showinfo("提示", "浏览器已启动。")
            return
        reuse = self.var_reuse_profile.get()
        user_data = self.var_user_data.get().strip() if reuse else None
        profile = self.var_profile_dir.get().strip() if reuse else "Default"

        self.importer = CozeImporter(
            reuse_profile=reuse,
            user_data_dir=user_data,
            profile_directory=profile,
            logger=self.logger
        )
        try:
            self.importer.start()
        except Exception as e:
            self.logger.info(str(e))
            messagebox.showerror("启动失败", str(e))
            self.importer = None
            return

        url = self.var_url.get().strip()
        if url:
            self.importer.open_url(url)
        self.logger.info("已启动浏览器并打开资源库 URL（如已设置）。")

    def close_browser(self):
        if self.importer:
            self.importer.close()
            self.importer = None
            self.logger.info("已关闭浏览器。")

    def start_import(self):
        if not self.files:
            messagebox.showwarning("提示", "请先加载文件列表。")
            return
        if not self.importer:
            self.start_browser()
            if not self.importer:
                return
            messagebox.showinfo("提示", "若需手动登录，请在浏览器完成登录后再点“已登录，开始导入”。")
            return
        if self.worker_thread and self.worker_thread.is_alive():
            messagebox.showinfo("提示", "导入进行中。")
            return

        self.stop_flag.clear()
        self.worker_thread = threading.Thread(target=self._worker, daemon=True)
        self.worker_thread.start()
        self.logger.info("开始批量导入…")

    def stop_import(self):
        self.stop_flag.set()
        self.logger.info("已请求停止（当前文件完成后停止）。")

    def _worker(self):
        try:
            success_cnt = 0
            total = len(self.files)
            for idx, item in enumerate(self.files, 1):
                if self.stop_flag.is_set():
                    self.logger.info("收到停止指令，准备结束。")
                    break

                self._q_set_status(item.path, "running", "进行中…")
                ok = False
                for attempt in range(RETRY_PER_FILE + 1):
                    try:
                        item.attempts += 1
                        self.logger.info(f"[{idx}/{total}] 导入：{item.name}（尝试 {attempt+1}）")
                        self.importer.import_zip(os.path.abspath(item.path))
                        ok = True
                        break
                    except Exception:
                        self.logger.exception(f"导入失败：{item.name}")
                        time.sleep(1.0)

                if ok:
                    success_cnt += 1
                    self._q_set_status(item.path, "success", "✅ 已完成")
                    self.logger.info(f"完成：{item.name}")
                else:
                    self._q_set_status(item.path, "fail", "❌ 失败")
                    self.logger.info(f"放弃：{item.name}")

                self._q_progress(idx, total, success_cnt)

            self.logger.info("批量导入结束。")
        except Exception:
            self.logger.exception("批量导入线程发生未捕获异常")

    def _q_set_status(self, iid, status, label):
        self.ui_queue.put(("status", iid, status, label))

    def _q_progress(self, current, total, success_cnt):
        self.ui_queue.put(("progress", current, total, success_cnt))

    def _ui_poll(self):
        try:
            while True:
                kind, *payload = self.ui_queue.get_nowait()
                if kind == "status":
                    iid, status, label = payload
                    if self.tree.exists(iid):
                        vals = self.tree.item(iid, "values")
                        self.tree.item(iid, values=(vals[0], label))
                elif kind == "progress":
                    current, total, success_cnt = payload
                    self.pb["maximum"] = max(1, total)
                    self.pb["value"] = current
                    self.var_counter.set(f"{current} / {total}（✅ {success_cnt}）")
                elif kind == "log":
                    self.txt.insert("end", payload[0] + "\n")
                    self.txt.see("end")
        except queue.Empty:
            pass
        self.after(100, self._ui_poll)


def main():
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()