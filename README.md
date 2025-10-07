# 🧩 Coze Bulk Import GUI

一个用于 **自动批量导入 Coze 工作流（Workflow）文件** 的 Python GUI 工具。
通过可视化界面选择 `.zip` 包并一键批量导入；支持**复用已登录浏览器会话**（user-data-dir + profile-dir），并且全程记录日志到 `logs/app.log`。

---

## 🚀 功能特性

* **批量导入**：扫描指定文件夹下的 `*.zip`（可自定义通配符），逐个上传并等待完成。
* **复用登录状态**：可勾选“复用已登录浏览器”，指定 `user-data-dir` 与 `profile-dir`，直接使用上次登录的账号。
* **导入进度可视化**：左侧文件列表实时显示状态（⏳ 等待 / 进行中… / ✅ 已完成 / ❌ 失败），底部进度条与计数同步更新。
* **稳定性**：单文件导入超时控制 + 失败重试（次数可配置）。
* **完整日志**：GUI 日志窗口 + 终端输出 + 文件日志（`logs/app.log`，时间戳格式）。
* **自适应布局**：使用分栏布局，**右侧日志恒定占窗口宽度的 1/3**，左侧文件列表占 2/3。

---

## 🧱 项目结构

```
CozelImport/
├── logs/
│   └── app.log                  # 运行时日志（程序自动生成/追加）
├── src/
│   └── main/
│       └── coze_bulk_import_gui.py   # 主程序入口
├── requirements.txt             # 依赖清单
└── README.md                    # 本文档
```

> 你本地还会有 `.venv/`（虚拟环境）和 `.gitignore` 等文件，未在上面展示。

---

## ⚙️ 环境准备

### 1) 创建并激活虚拟环境

**Windows**

> 💡 PowerShell 与 CMD 的激活命令不同，请根据你使用的终端选择。

- **PowerShell（VS Code 默认终端）**  
  ```powershell
  python -m venv .venv
  & .\.venv\Scripts\Activate.ps1
  ```
  
  如果出现提示“已禁用在此系统上运行脚本”，执行：
  ```powershell
  Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
  ```
  
  然后重新激活。

- **CMD（命令提示符）**
  ```cmd
  python -m venv .venv
  .\.venv\Scripts\activate.bat
  ```
  
**macOS / Linux**

```bash
python -m venv .venv
source .venv/bin/activate
```

### 2) 安装依赖

```bash
pip install -r requirements.txt
```

> 主要依赖：`selenium`、`webdriver-manager`（用于自动安装/管理 ChromeDriver）。
> `tkinter` 随大多数 Python 发行版自带；`logging` 为标准库。

---

## 📕 使用方法

### 启动

```bash
python src/main/coze_bulk_import_gui.py
```

### 在 GUI 中操作

1. **资源库 URL**：可输入你的 Coze “资源库”页面地址（也可以留空，稍后手动导航）。

![网址示例](https://i.postimg.cc/3rv8bmnK/327e74679653ddd8563399718b7f6a9d.png)

2. **复用已登录浏览器（推荐）**：

   * 勾选“复用已登录浏览器”。
   * `user-data-dir`：选择你的 **Chrome 用户数据目录**。

     * Windows 常见：`C:\Users\<你的用户名>\AppData\Local\Google\Chrome\User Data`
     * macOS：`~/Library/Application Support/Google/Chrome`
     * Linux：`~/.config/google-chrome`

     💡 **首次使用建议**：为了避免影响你平时的浏览器数据，推荐第一次使用时选择一个**全新的空目录**（例如 `C:\CozeChromeProfile` 或 `~/CozeChromeProfile`），作为本应用专用的浏览器账户数据目录。Chrome 会在其中自动生成所需文件，后续导入操作都可复用该目录。

   * `profile-dir`：Chrome 配置文件夹，一般为 `Default`，或类似 `Profile 1`、`Profile 2`。
3. **选择文件夹**：选择包含工作流 `.zip` 包的目录，点击“加载文件”。
4. **启动浏览器并打开 URL**：程序会启动 Chrome 并（如填写了 URL）打开该地址。
5. 如需手动登录，在浏览器中完成一次登录即可（如果勾选了复用，下次会自动带上登录态）。
6. 点击 **“已登录，开始导入”**，程序将按顺序执行导入，状态会在左侧表格中更新，日志在右侧窗口及 `logs/app.log` 中可见。
7. 可在过程中点击 **“停止”**，会在当前文件处理完后停止批量导入。

---

## 🔧 可配置参数（`coze_bulk_import_gui.py` 顶部）

```python
DEFAULT_START_URL = ""      # 你的资源库URL，可留空
FILE_PATTERNS = ["*.zip"]   # 扫描的文件模式；可改成 ["Workflow-*.zip"] 等
WAIT_SEC = 20               # 等待元素可点击/可见的显式等待时间（秒）
IMPORT_TIMEOUT = 90         # 单文件导入的最大等待时间（秒）
RETRY_PER_FILE = 1          # 失败额外重试次数（总尝试=1+该值）

# 日志目录
ROOT_DIR = <项目根目录>
LOG_DIR = <项目根目录>/logs
LOG_PATH = <项目根目录>/logs/app.log
```

> 日志格式：`YYYY-MM-DD HH:MM:SS | message`
> GUI、终端与 `logs/app.log` 的内容一致。

---

## 🧭 复用已登录浏览器的细节

* 启动参数通过 Selenium 的 `ChromeOptions` 设置：

  * `--user-data-dir=<用户数据目录>`
  * `--profile-directory=<配置文件夹名称>`
* **常见问题**

  1. **已在运行的 Chrome 占用 Profile**
     如果报“无法启动，Profile 正被占用/仅允许单实例”等，请先完全关闭所有 Chrome 窗口，再启动本程序。
  2. **复制一份用户数据目录**
     若你希望在不影响当前浏览器的情况下运行自动化，可将 `User Data` 复制到一个新目录，例如 `User Data (CozeImport)`，并指向它。
  3. **找不到登录态**
     检查 `profile-dir` 是否正确（`Default` vs `Profile 1` 等）。在 Chrome 地址栏输入 `chrome://version/` 可查看当前 Profile 路径与名称。

---

## 🧪 运行效果

* 左侧文件列表：显示文件名与导入状态；完成后显示“✅ 已完成”，失败则为“❌ 失败”。
* 右侧日志：**宽度固定为窗口的 1/3**，记录运行时的关键事件、错误与重试信息。
* 底部进度区：显示当前进度（`x / y（✅ n）`）与可视化进度条。

---

## 🐞 故障排查

* **浏览器打不开 / 启动报错**

  * 确认已安装 Chrome；
  * 确认 `webdriver-manager` 已为你的 Chrome 安装到匹配的驱动版本；
  * 若启用了“复用已登录浏览器”，先关闭所有 Chrome 窗口再试，或改用复制出来的用户数据目录。
* **页面元素找不到**

  * 页面布局若有更新，可能需要调整元素定位（代码中已提供多个候选定位器）。
* **一直等待导入完成**

  * 可调整 `IMPORT_TIMEOUT`；
  * 查看 `logs/app.log` 中是否有异常堆栈，或是否出现了平台的防刷/风控校验。

---

## 🧾 版本记录

**v1.0.1**

* 新增：复用已登录浏览器（user-data-dir + profile-dir）
* 新增：文件/终端/GUI 同步日志，使用时间戳格式
* 新增：分栏布局，右侧日志固定 1/3
* 优化：异常捕获与提示

**v1.0.0**

* 初始版本：批量导入工作流 ZIP，GUI 进度显示，完成打勾

---

## 📜 许可与注意

本项目仅用于**个人自动化与学习**。请遵守 Coze 平台的使用条款，不要进行违反规则的批量操作或抓取。
你对使用本工具产生的风险与后果需自负。