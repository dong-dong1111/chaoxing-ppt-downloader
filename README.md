# 学习通章节课件批量下载器

一个用来把**学习通（超星）**课程章节里的 PPT / PDF 等文档课件保存到本地的开源小工具。
网页上不给你下载按钮没关系：预览页背后本来就带着签名直链，本工具帮你自动取出来并下载。

提供两种用法：

- **图形界面**（Windows 双击即用，不懂代码也可以）
- **命令行**（可批量、可写进脚本、跨平台）

> 仅用于备份**自己已选课程**的公开课件，方便离线复习。请勿用于传播、转售或任何商业用途；下载的内容版权归原作者与平台所有。

---

## 特性

- 支持两种章节页地址：`mooc1.chaoxing.com/knowledge/cards?...knowledgeid=...` 和 `mooc1.chaoxing.com/mycourse/studentstudy?...chapterId=...`（自动转换）
- 一章里有多个文档时会逐个下载，自动跳过视频、图片等非文档附件
- 文件名自动使用课件原始名称（如 `2.2 线性表的顺序表示和实现.pptx`）
- 已存在且大小一致的课件自动跳过，可加 `--force` 强制重下
- Cookie 支持自动从 Edge / Chrome 读取，也支持手动粘贴或从文件读取
- 还带一个离线模式：解析你已经「另存为」的网页（不需要 Cookie，也不需要登录）

---

## 环境要求

- Python 3.9+（建议 3.10 及以上）
- 依赖：`requests`、`browser-cookie3`（见 `requirements.txt`）
- 图形界面仅支持 Windows；命令行在 macOS / Linux 上同样可用（配合 `--cookie`）

---

## 安装

### 方式一：直接下载 exe（推荐，Windows 10/11 64 位）

不想装 Python 的同学，直接到 [**Releases**](https://github.com/dong-dong1111/chaoxing-ppt-downloader/releases/latest) 下载 `chaoxing-ppt-downloader-v1.0.0-win64.zip`（约 25 MB）：

1. 解压到任意文件夹
2. 双击 **`学习通PPT下载器.exe`** 即可，无需安装任何环境
3. 若 Windows 弹出「已保护你的电脑」，点「更多信息」→「仍要运行」（未签名程序的正常提示）
4. 首次启动约 3~8 秒（自解压运行库），属于正常现象；课件默认保存在 exe 同目录的 `downloads\`

### 方式二：从源码运行（Windows 小白一键）

1. 安装 [Python](https://www.python.org/downloads/) 或 Anaconda（安装时勾选 Add to PATH）
2. 下载本仓库（`Code` → `Download ZIP`，或 `git clone`）
3. 双击 **`安装依赖.bat`**，等它跑完（只做一次）
4. 双击 **`一键下载PPT.bat`** 打开图形界面

### 方式三：命令行

```bash
git clone https://github.com/dong-dong1111/chaoxing-ppt-downloader.git
cd chaoxing-ppt-downloader
pip install -r requirements.txt
```

---

## 图形界面用法

1. 打开课程页面，复制要下载的章节网址（浏览器地址栏里带 `knowledgeid=` 或 `chapterId=` 的那个）
2. 双击 `一键下载PPT.bat`
3. 把网址粘贴到文本框（支持一次粘贴多行）
4. Cookie 一栏：
   - 点 **从浏览器读取** 自动获取（Edge / Chrome 已登录学习通即可）
   - 若弹窗提示「需要关闭浏览器」：点「是」，程序会自动关闭 Edge / Chrome 再读取（浏览器运行时 Windows 会锁住 Cookie 数据库），重开浏览器后标签页一般会自动恢复
   - 也可以按 `F12` 手动复制 Cookie 粘贴（见下方「手动获取 Cookie」）
5. 点 **开始下载**，下方日志会显示进度，文件保存在 `downloads\`（可改目录、点「打开目录」）

Cookie 和保存目录会记在本机 `.cx_config.json`（已在 `.gitignore` 中，不会被提交），下次打开不用重填。

---

## 手动获取 Cookie

任选一种：

1. 浏览器按 `F12` → **网络（Network）** → 刷新页面 → 点任意一个 `mooc1.chaoxing.com` 的请求 → 在「请求标头」里找到 `Cookie:`，复制**冒号后面的整串内容**
2. 或在浏览器地址栏执行 `javascript:document.write(document.cookie)` 查看（部分字段可能不全，优先用方法 1）

Cookie 形如：`route=...; _uid=...; UID=...; fid=...; ...`

---

## 命令行用法

```bash
# 1) 直接下载一个或多个章节（自动尝试读取本机浏览器 Cookie）
python chaoxing_ppt.py "章节URL1" "章节URL2"

# 2) 手动指定 Cookie（浏览器开着、自动读取失败时最稳）
python chaoxing_ppt.py --cookie "粘贴Cookie" "章节URL"

# 3) 从文件读 Cookie
python chaoxing_ppt.py --cookie-file cookie.txt "章节URL"

# 4) URL 存在文本文件里（一行一个，# 开头为注释）
python chaoxing_ppt.py --cookie "..." --list urls.txt

# 5) 用同一个课程地址批量换 knowledgeid 下载（点左侧各章节目录，地址里可看到编号）
python chaoxing_ppt.py --cookie "..." --kids 1242009503,1242009574,1253099021 "任一章节URL"

# 6) 离线模式：解析之前「另存为 → 网页，全部」得到的 file.html（不需要 Cookie）
python chaoxing_ppt.py --from-html "C:/.../页面_files/file.html" -o downloads
```

### 参数

| 参数 | 说明 |
|---|---|
| `urls` | 章节页网址，可多个 |
| `-c, --cookie` | Cookie 字符串（从浏览器请求头复制） |
| `--cookie-file` | 存有 Cookie 字符串的文本文件 |
| `--browser {edge,chrome,auto}` | 从哪个浏览器读 Cookie，默认 `auto` |
| `-o, --out` | 保存目录，默认 `downloads` |
| `--list` | 从文本文件逐行读取网址 |
| `--kids` | 逗号分隔的 knowledgeid 列表，配合一个网址作模板批量替换 |
| `--from-html` | 离线模式：解析已另存的 `file.html` 或所在目录 |
| `--force` | 已存在也重新下载 |

---

## 常见问题

**Q：提示「自动读取 Cookie 失败」/ PermissionError？**
浏览器运行时会锁住 Cookie 数据库。图形界面会弹窗询问是否自动关闭 Edge / Chrome 后重试，点「是」即可；也可以手动按 `F12` 复制 Cookie 粘贴进去（只保存在本机）。

**Q：浏览器地址栏直接打开直链报 403？**
下载服务器会校验 `Referer`，浏览器直接访问不带，所以被拒。用本工具下载即可（它会带上正确的 Referer）；命令行用 `curl` 手动测时可加 `-e "https://pan-yz.chaoxing.com/"`。

**Q：提示「没在章节页里解析到课件下载地址」？**
- 该章节可能没有文档附件（只有视频 / 图片 / 链接）
- 或者 Cookie 已失效 → 重新登录后取新 Cookie
- 或者网址不是章节页（例如课程首页）

**Q：下载的文件名和网页上的不一致？**
优先使用服务端 `Content-Disposition` 里的原始文件名；重名会正常覆盖，可自行重命名。

**Q：Mac / Linux 能用吗？**
命令行可以（`--cookie` 模式跨平台）；图形界面和 `.bat` 只针对 Windows。

---

## 原理（不依赖浏览器扩展）

1. 带着登录 Cookie 请求章节页，拿到页面 HTML
2. 从页面里的文档附件标签解析 `objectid`
3. 调 `https://mooc1.chaoxing.com/ananas/status/<objectid>?flag=normal`，返回 JSON 里有 `download`（带签名、带有效期的直链）和 `filename`（原始文件名）
4. 带 `Referer: https://pan-yz.chaoxing.com/` 下载原始文件

早期版本 / 离线模式走的是另一条路：解析预览页 `file.html` 里的 `fileinfo.download` 字段。两条路都在代码里，优先用前者。

> 直链签名会过期，但每次运行都是现取现用，不用手管。

---

## 项目结构

```
chaoxing-ppt-downloader/
├── chaoxing_ppt.py      # 核心：解析 + 下载（命令行入口）
├── cx_downloader.pyw    # 图形界面（导入 chaoxing_ppt）
├── 一键下载PPT.bat        # Windows 双击启动 GUI
├── 安装依赖.bat           # Windows 一键 pip install
├── build_exe.bat        # 重新打包成单文件 exe（PyInstaller）
├── app.ico              # 图标
├── requirements.txt
├── docs/
│   └── 手动下载方法.md    # 不用脚本时的手动步骤
├── .gitignore           # 已排除 Cookie 配置与下载内容
└── LICENSE
```

---

## 自己打包 exe

想改代码后重新发布安装包：

```bash
pip install pyinstaller pillow
build_exe.bat
```

产物在 `dist\ChaoxingPPTDownloader.exe`（单文件、免安装，已内置 Python 运行库与全部依赖）。

---

## 免责声明

- 本项目仅供学习交流与个人备份使用，与学习通 / 超星官方无关。
- 请自行确认下载与使用行为符合学校规定及平台条款；因使用本项目产生的任何纠纷由使用者自负。
- 如平台调整接口或页面结构，脚本可能失效，欢迎提 Issue / PR。

## License

MIT
