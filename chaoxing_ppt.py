# -*- coding: utf-8 -*-
"""学习通 / 超星 课程章节课件（PPT 等文档）批量下载器 — 命令行核心模块。

用法见 README.md 或执行 `python chaoxing_ppt.py -h`。

原理：
  1. 带登录 Cookie 请求章节页（knowledge/cards 或 mycourse/studentstudy）
  2. 取出页面里每个文档附件的 objectid
  3. 调 /ananas/status/<objectid>?flag=normal 拿签名直链与原始文件名
  4. 附带正确 Referer 下载原始文件（网页上的"下载"按钮被前端隐藏，但直链有效）

依赖：pip install requests browser-cookie3
"""
import argparse
import html
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urljoin, urlparse, parse_qs, urlunparse, urlencode

import requests

# 供直接 import 本模块时使用（命令行入口会重新赋值）
ARGS = SimpleNamespace(force=False)

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36")

# 从预览页 file.html 里取签名下载地址，形如  'download':'https://d0.cldisk.com/download/xxx'
RE_DOWNLOAD = re.compile(r"""['"]?download['"]?\s*:\s*['"]([^'"]+)['"]""")
# 课件原始文件名，形如  'name':'2.2 线性表的顺序表示和实现.pptx'
RE_NAME = re.compile(r"""['"]?name['"]?\s*:\s*['"]([^'"]+\.(?:pptx?|pdf|docx?|xlsx?|mp4))['"]""", re.I)
RE_IFRAME = re.compile(r"""<iframe[^>]+src\s*=\s*["']([^"']+)["']""", re.I)
RE_OBJECTID = re.compile(r"""objectid['"]?\s*[:=]\s*['"]?([0-9a-zA-Z]{16,})""", re.I)


def log(msg):
    print(msg, flush=True)


def load_cookies_from_browser(browser="edge"):
    """尝试直接读取本机浏览器 Cookies 数据库。返回 requests 可用的 cookie 字典，失败返回 None。"""
    try:
        import browser_cookie3
    except ImportError:
        log("[!] 未安装 browser-cookie3（pip install browser-cookie3），改用 --cookie")
        return None

    cands = []
    local = os.environ.get("LOCALAPPDATA", "")
    if browser in ("edge", "auto"):
        cands.append(("edge", browser_cookie3.edge,
                      os.path.join(local, r"Microsoft\Edge\User Data\Default\Network\Cookies")))
    if browser in ("chrome", "auto"):
        cands.append(("chrome", browser_cookie3.chrome,
                      os.path.join(local, r"Google\Chrome\User Data\Default\Network\Cookies")))

    tmpdir = tempfile.mkdtemp(prefix="cx_ck_")
    try:
        for name, fn, db in cands:
            if not os.path.exists(db):
                continue
            tmpdb = os.path.join(tmpdir, name + ".db")
            try:
                # 浏览器运行中 DB 可能被独占锁住，先复制一份再读
                shutil.copy2(db, tmpdb)
                cj = fn(cookie_file=tmpdb, domain_name="chaoxing.com")
                cookies = {c.name: c.value for c in cj}
                if cookies:
                    log(f"[i] 已从 {name} 读取学习通 Cookie：{len(cookies)} 个")
                    return cookies
            except Exception as e:
                log(f"[!] 从 {name} 读取 Cookie 失败：{type(e).__name__}: {e}")
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    return None


def parse_cookie_arg(s):
    cookies = {}
    for part in s.split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            cookies[k.strip()] = v.strip()
    return cookies


def fix_mojibake(s):
    """requests 按 latin-1 解响应头，中文文件名会乱码，这里按 UTF-8 还原。"""
    try:
        return s.encode("latin-1").decode("utf-8")
    except Exception:
        return s


def sanitize(name):
    name = html.unescape(name).strip()
    name = re.sub(r'[\\/:*?"<>|\r\n]+', " ", name)
    name = re.sub(r"\s+", " ", name).strip(" .")
    return name


def extract_download_url(text, base_url=""):
    """从 HTML/JS 文本里取下载直链、文件名。"""
    m = RE_DOWNLOAD.search(text)
    if not m:
        return None, None
    url = html.unescape(m.group(1)).replace("\\/", "/").replace("&amp;", "&")
    if url.startswith("//"):
        url = "https:" + url
    elif url.startswith("/"):
        url = urljoin(base_url, url)
    nm = RE_NAME.search(text)
    fname = sanitize(nm.group(1)) if nm else None
    return url, fname


DOC_EXTS = {"pptx", "ppt", "pdf", "doc", "docx", "xls", "xlsx", "txt", "wps"}
RE_OBJID = re.compile(r"""["']?objectid["']?\s*:\s*["']([0-9a-fA-F]{24,40})["']""", re.I)


def find_doc_attachments(text):
    """章节页里每个插入的文档 iframe / attachments 都带 objectid，按出现顺序去重返回。"""
    txt = html.unescape(text)
    out = []
    for m in RE_OBJID.finditer(txt):
        oid = m.group(1)
        if oid not in out:
            out.append(oid)
    return out


def fetch_file_status(sess, objectid):
    """学习通正式接口：/ananas/status/<objectid>?flag=normal
    返回 {download: 签名直链, filename: 原始文件名, ...}；失败返回 None。"""
    try:
        r = sess.get(f"https://mooc1.chaoxing.com/ananas/status/{objectid}?flag=normal",
                     timeout=30, headers={"User-Agent": UA,
                                          "Referer": "https://mooc1.chaoxing.com/"})
        data = r.json()
        if isinstance(data, dict) and data.get("status") == "success" and data.get("download"):
            return data
    except Exception:
        pass
    return None


def resolve_from_cards_html(text, sess, base_url):
    """给定章节页 HTML：先看自身，再看 iframe 预览页，返回 (download_url, filename)。"""
    url, fname = extract_download_url(text, base_url)
    if url:
        return url, fname

    srcs = RE_IFRAME.findall(text)
    # 优先取 ananas 预览或 file.html 之类 iframe
    srcs.sort(key=lambda s: (0 if ("ananas" in s or "file.html" in s or "ppt" in s.lower()) else 1))
    for src in srcs:
        src = html.unescape(src)
        if src.startswith("//"):
            src = "https:" + src
        full = urljoin(base_url, src)
        try:
            r = sess.get(full, timeout=30, headers={"User-Agent": UA, "Referer": base_url})
        except Exception as e:
            log(f"    iframe 请求失败 {full[:80]} : {e}")
            continue
        url, fname = extract_download_url(r.text, full)
        if url:
            return url, fname

    # 兜底：页面里的 objectid 拼预览地址（不同版本学习通路径可能不同，仅尝试）
    mo = RE_OBJECTID.search(text)
    if mo:
        log(f"    [!] 未找到嵌套下载地址，objectid={mo.group(1)}（可把该章节页另存为后发我适配）")
    return None, None


def download(sess, url, fname, out_dir, referer="https://pan-yz.chaoxing.com/", fallback_stem="course"):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    with sess.get(url, stream=True, timeout=120, allow_redirects=True,
                  headers={"User-Agent": UA, "Referer": referer}) as r:
        r.raise_for_status()
        # 文件名优先级：URL 里 /download/ 后面的名字 > 预览页 name 字段 > Content-Disposition
        disp = fix_mojibake(r.headers.get("Content-Disposition", ""))
        cd_name = None
        if disp:
            # 优先 filename*=UTF-8''...，其次 filename=...
            m = re.search(r"filename\*\s*=\s*(?:UTF-8''|utf-8''|)([^;]+)", disp, re.I) \
                or re.search(r"filename\s*=\s*([^;]+)", disp, re.I)
            if m:
                from urllib.parse import unquote
                cd_name = sanitize(unquote(m.group(1).strip('" ')))
        ct = r.headers.get("Content-Type", "")
        if cd_name:
            fname = cd_name
        if not fname:
            path_name = os.path.basename(urlparse(url).path)
            if path_name and path_name not in ("download", ""):
                fname = sanitize(path_name)
        if not fname:
            fname = fallback_stem

        dest = out_dir / fname
        # 已存在且大小非 0 则跳过（除非 --force）
        tmp = dest.with_suffix(dest.suffix + ".part")
        total = 0
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1024 * 64):
                if chunk:
                    f.write(chunk)
                    total += len(chunk)

    if total == 0:
        tmp.unlink(missing_ok=True)
        raise RuntimeError("下载内容为空（签名链接可能已过期）")

    if dest.exists() and not ARGS.force:
        # 覆盖前比较大小，避免无谓覆盖
        if dest.stat().st_size == total:
            tmp.unlink(missing_ok=True)
            log(f"    = 已存在且大小一致，跳过：{dest.name} ({total // 1024} KB)")
            return dest
    os.replace(tmp, dest)
    log(f"    ✔ 已保存：{dest.name}  ({total // 1024} KB, {ct.split(';')[0]})")
    return dest


def normalize_chapter_url(url):
    """把「章节详情页」studentstudy?...chapterId=xxx 转成真正含课件的 knowledge/cards 地址。
    chapterId 与 knowledgeid 是同一个编号，换路径即可。"""
    p = urlparse(url)
    q = parse_qs(p.query)

    def g(*names):
        for n in names:
            for k, v in q.items():
                if k.lower() == n.lower() and v:
                    return v[0]
        return None

    kid = g("knowledgeid", "chapterId")
    cid = g("courseid", "courseId")
    clz = g("clazzid", "clazzId")
    cpi = g("cpi")
    if kid and cid and clz and cpi:
        if "studentstudy" in p.path.lower() or "knowledge/cards" not in p.path.lower():
            return ("https://mooc1.chaoxing.com/knowledge/cards?"
                    f"clazzid={clz}&courseid={cid}&knowledgeid={kid}"
                    f"&num=0&cpi={cpi}&ut=s&mooc2={g('mooc2') or '1'}")
    return url


def replace_knowledgeid(url, kid):
    p = urlparse(url)
    q = parse_qs(p.query)
    q["knowledgeid"] = [str(kid)]
    new_q = urlencode({k: v[0] for k, v in q.items()})
    return urlunparse(p._replace(query=new_q))


def guess_filename_from_title(text):
    m = re.search(r"<title>(.*?)</title>", text, re.S)
    return sanitize(m.group(1)) if m else None


def handle_cards_url(sess, cards_url, out_dir):
    raw_url = cards_url
    cards_url = normalize_chapter_url(cards_url)
    if cards_url != raw_url:
        log(f"[i] 已把章节详情地址换成课件地址：{cards_url}")
    log(f"[*] 章节页：{cards_url}")
    r = sess.get(cards_url, timeout=30, headers={"User-Agent": UA})
    if r.status_code != 200 or ("passport" in r.url and "login" in r.url):
        log(f"    ✘ 打开失败（HTTP {r.status_code}，可能未登录或 Cookie 失效/不完整）")
        return False
    if len(r.text) < 800:
        log(f"    ✘ 返回内容过短（{len(r.text)} 字节），可能被登录页拦截")
        return False

    # 1) 首选：页面里每个文档附件的 objectid -> /ananas/status 接口拿签名直链 + 原始文件名
    jobs = []
    objids = find_doc_attachments(r.text)
    for oid in objids:
        st = fetch_file_status(sess, oid)
        if not st:
            continue
        fname = sanitize(st.get("filename") or "")
        ext = fname.rsplit(".", 1)[-1].lower() if "." in fname else ""
        if ext and ext not in DOC_EXTS:
            continue  # 视频/图片等非文档附件跳过
        jobs.append((st["download"], fname))
    # 2) 兜底：旧办法，从内嵌预览页 HTML 里找 download 字段
    if not jobs:
        url, fname = resolve_from_cards_html(r.text, sess, r.url)
        if url:
            jobs.append((url, fname))
    if not jobs:
        log("    ✘ 没在章节页里解析到课件下载地址（该章节可能不是 PPT，或页面结构不同）")
        return False

    stem = guess_filename_from_title(r.text) or "course"
    ok = 0
    for url, fname in jobs:
        try:
            download(sess, url, fname, out_dir, fallback_stem=stem)
            ok += 1
        except Exception as e:
            log(f"    ✘ 下载失败：{type(e).__name__}: {e}")
    return ok > 0


def main():
    global ARGS
    ap = argparse.ArgumentParser(description="学习通章节课件批量下载")
    ap.add_argument("urls", nargs="*", help="章节页 URL（可多个）")
    ap.add_argument("-c", "--cookie", help="Cookie 请求头字符串")
    ap.add_argument("--cookie-file", help="包含 Cookie 字符串的文本文件")
    ap.add_argument("--browser", choices=["edge", "chrome", "auto"], default="auto",
                    help="直接从哪个浏览器读 Cookie（默认 auto）")
    ap.add_argument("-o", "--out", default="downloads", help="保存目录（默认 downloads）")
    ap.add_argument("--list", help="从文本文件读 URL（每行一个）")
    ap.add_argument("--kids", help="knowledgeid 列表（逗号分隔），配合一个章节 URL 作模板批量替换")
    ap.add_argument("--from-html", help="离线模式：解析已另存的 file.html / cards 目录")
    ap.add_argument("--force", action="store_true", help="已存在也重新下载")
    ARGS = ap.parse_args()

    sess = requests.Session()

    # 离线模式
    if ARGS.from_html:
        p = Path(ARGS.from_html)
        if p.is_dir():
            cands = list(p.glob("*.html")) + list(p.glob("*.htm"))
            # file.html 优先
            cands.sort(key=lambda x: (0 if x.name.lower() == "file.html" else 1, x.name))
            texts = [(c, c.read_text(encoding="utf-8", errors="ignore")) for c in cands]
            base = "https://mooc1.chaoxing.com/"
        else:
            texts = [(p, p.read_text(encoding="utf-8", errors="ignore"))]
            base = "https://mooc1.chaoxing.com/"
        fname = None
        for path, text in texts:
            url, fname = extract_download_url(text, base)
            if url:
                log(f"[i] 从 {path.name} 解析到下载地址")
                try:
                    download(sess, url, fname, ARGS.out)
                    return
                except Exception as e:
                    log(f"    ✘ 下载失败：{e}")
        log("✘ 没有在给定 HTML 中找到 download 地址")
        sys.exit(1)

    urls = list(ARGS.urls)
    if ARGS.list:
        urls += [ln.strip() for ln in Path(ARGS.list).read_text(encoding="utf-8", errors="ignore").splitlines()
                 if ln.strip() and not ln.strip().startswith("#")]
    if not urls:
        ap.print_help()
        sys.exit(2)

    if ARGS.kids:
        tpl = urls[0]
        kids = [k.strip() for k in ARGS.kids.split(",") if k.strip()]
        urls = [replace_knowledgeid(tpl, k) for k in kids]

    # Cookie
    if ARGS.cookie:
        sess.cookies.update(parse_cookie_arg(ARGS.cookie))
    elif ARGS.cookie_file:
        sess.cookies.update(parse_cookie_arg(Path(ARGS.cookie_file).read_text(encoding="utf-8").strip()))
    else:
        ck = load_cookies_from_browser(ARGS.browser)
        if not ck:
            log("\n未取得登录 Cookie。请用浏览器 F12 复制 Cookie 后重试：")
            log('  python chaoxing_ppt.py --cookie "粘贴Cookie" "章节URL"')
            sys.exit(1)
        sess.cookies.update(ck)

    ok = fail = 0
    for u in urls:
        if handle_cards_url(sess, u, ARGS.out):
            ok += 1
        else:
            fail += 1
    log(f"\n完成：成功 {ok} 个，失败 {fail} 个；保存目录：{Path(ARGS.out).resolve()}")


if __name__ == "__main__":
    ARGS = None
    main()
