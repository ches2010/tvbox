"""新6V（New6v）爬虫 — Python 版。

来源：qist/tvbox 的 jar/XYQ.jar → com.github.catvod.spider.New6v（反编译完整，无 jadx 失败方法）。
站点：https://www.xb6v.com （新版6V电影，磁力/ed2k 下载站，没有在线播放源）。

与 Java 版一一对应：
  - 站点根：默认 http://www.xb6v.com，config 的 ext 非空时覆盖（Java: init(context, str) → f105 = str）；
  - 请求头：固定 User-Agent（Chrome/94 那条）+ Referer = 站点根（Java: m103()）；
  - homeContent：抓首页 `ul#menus a`，type_id=href、type_name=文字，跳过「首页/最新/旧版」；
  - categoryContent：第 1 页模板 `{cateId}`，第 2 页起 `{cateId}index_{pg}.html`；
    tid 自带 `.html` 时直接返回空列表（Java 同款短路）；
    条目取 `ul#post_container li`：标题 `h2`、封面 `img@src`、简介 `.info_date`；
    标题含「《…》」时走 Java 的特判分支（从「《」处截断）；
  - 封面地址后追加 `@Headers={"User-Agent": ...}`（Java: m102()，TVBox 的图片请求头写法）；
  - detailContent：标题 `div#content>div>h1`，封面 `div#post_content img`，
    剧集取 `div#post_content a[href^=magnet],a[href^=ed2k]`；
    ed2k 用 `\\|file\\|(.*?)\\|` 取名、magnet 用 `(^|&)dn=([^&]*)(&|$)` 取名（对 URL 解码后的 href 匹配）；
    线路名固定「新6V」，集用 `#` 连接，集名与播放值用 `$` 分隔；
  - playerContent：`tvbox`/`ed2k:` 开头 → parse=0 直接交给 App；
    其它 → parse=1（交 App 嗅探）并带 User-Agent 头（Java 同款）；
  - searchContent：POST 表单 show=title&tempid=1&tbname=article&mid=1&dopost=search&keyboard=<关键词>。
    Java 写的是 /e/search/index.php，实测已 404；站点表单现在提交到 /e/search/so.php，
    故本版先试 index.php、失败再回落 so.php（两处字段完全相同）。

限制：站点只有磁力/ed2k，没有 m3u8/mp4，播放一律 parse=1 交 App 嗅探或下载器处理。
"""
import json
import re
from urllib.parse import quote

from base.spider import Spider as BaseSpider

TIMEOUT = 15000
SITE_DEFAULT = "http://www.xb6v.com"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/94.0.4606.54 Safari/537.36")
SKIP_MENU = ("首页", "最新", "旧版")
MAX_PAGE = 2147483647          # Java 用 Integer.MAX_VALUE 表示「总页数未知，继续翻」
VOID_TAGS = ("img", "br", "input", "meta", "link", "hr", "source")


def _text(html):
    t = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", str(html or ""))
    t = re.sub(r"(?s)<[^>]+>", " ", t)
    for a, b in (("&amp;", "&"), ("&nbsp;", " "), ("&lt;", "<"), ("&gt;", ">"),
                 ("&quot;", '"'), ("&#39;", "'"), ("&middot;", "·")):
        t = t.replace(a, b)
    return re.sub(r"\s+", " ", t).strip()


def _attr(block, name):
    m = re.search(name + r"\s*=\s*[\x22\x27]([^\x22\x27]*)[\x22\x27]", str(block or ""), re.I)
    return m.group(1) if m else ""


def _open_tags(html, tok):
    """支持 tag/缺省标签 + #id + 多个 .class + [attr] / [attr=val] / [attr^=val]。"""
    tok = str(tok or "").strip()
    if not tok:
        return []
    m = re.match(r"^([a-zA-Z][a-zA-Z0-9]*)?((?:[#.][\w-]+|\[[^\]]+\])*)$", tok)
    if not m:
        return []
    tag = m.group(1) or "[a-zA-Z][a-zA-Z0-9]*"
    sel = m.group(2) or ""
    idd, classes, attrs = "", [], []
    for part in re.findall(r"[#.][\w-]+|\[[^\]]+\]", sel):
        if part[0] == "#":
            idd = part[1:]
        elif part[0] == ".":
            classes.append(part[1:])
        else:
            body = part[1:-1]
            if "^=" in body:
                k, v = body.split("^=", 1)
                attrs.append((k.strip(), v.strip().strip('"\''), True))
            elif "=" in body:
                k, v = body.split("=", 1)
                attrs.append((k.strip(), v.strip().strip('"\''), False))
            else:
                attrs.append((body.strip(), None, False))
    out = []
    for mm in re.finditer(r"<(" + tag + r")\b([^>]*)>", str(html or ""), re.I):
        if idd and _attr(mm.group(0), "id") != idd:
            continue
        if classes:
            cl = _attr(mm.group(0), "class").split()
            if not all(c in cl for c in classes):
                continue
        ok = True
        for k, v, pref in attrs:
            av = _attr(mm.group(0), k)
            if v is None:
                if not av:
                    ok = False
                    break
            elif pref:
                if not av.startswith(v):
                    ok = False
                    break
            elif av != v:
                ok = False
                break
        if not ok:
            continue
        out.append((mm.group(0), mm.start()))
    return out

def _block(html, open_tag, start=None):
    """取开标签对应的完整元素块；void 标签直接返回开标签本身。start 为开标签在 html 中的位置。"""
    m = re.match(r"<([a-zA-Z][a-zA-Z0-9]*)", str(open_tag or ""))
    if not m:
        return open_tag
    tag = m.group(1).lower()
    if tag in VOID_TAGS:
        return open_tag
    text = str(html or "")
    if start is None:
        start = text.find(open_tag)
    if start < 0:
        return open_tag
    depth, pos = 0, start
    pat = re.compile(r"<(/?)%s\b[^>]*>" % re.escape(tag), re.I)
    while True:
        mm = pat.search(text, pos)
        if not mm:
            return text[start:]
        if mm.group(1) == "/":
            depth -= 1
            if depth == 0:
                return text[start:mm.end()]
        elif not mm.group(0).endswith("/>"):
            depth += 1
        pos = mm.end()


def _sel_tokens(sel):
    """按空白/ > 拆分选择器，但保留 [] 与 () 内的空格（如 [rel=category tag]）。"""
    out = []
    buf = ""
    depth = 0
    for ch in str(sel or ""):
        if ch in "[(":
            depth += 1
            buf += ch
        elif ch in "])":
            depth = max(0, depth - 1)
            buf += ch
        elif depth == 0 and (ch.isspace() or ch == ">"):
            if buf.strip():
                out.append(buf.strip())
            buf = ""
        else:
            buf += ch
    if buf.strip():
        out.append(buf.strip())
    return out


def _select(html, selector):
    """支持逗号分组、空格后代、> 子代的极简选择器，返回元素块列表。"""
    out = []
    for part in [p.strip() for p in str(selector or "").split(",") if p.strip()]:
        tokens = [t for t in re.split(r"[\s>]+", part) if t]
        cur = [str(html or "")]
        for tok in tokens:
            nxt = []
            for block in cur:
                for open_tag, pos in _open_tags(block, tok):
                    nxt.append(_block(block, open_tag, pos))
            cur = nxt
            if not cur:
                break
        out.extend(cur)
    return out


ED2K_NAME = re.compile(r"\\|file\\|(.*?)\\|")
MAGNET_DN = re.compile(r"(^|&)dn=([^&]*)(&|$)")


def _unquote(text):
    """Java URLDecoder.decode 同款：按 %XX 还原字节后用 UTF-8 解码（不把 + 当空格）。"""
    text = str(text or "")
    out = bytearray()
    i = 0
    while i < len(text):
        if text[i] == "%" and i + 2 < len(text) + 1:
            try:
                out.append(int(text[i + 1:i + 3], 16))
                i += 3
                continue
            except Exception:
                pass
        out.extend(text[i].encode("utf-8", "replace"))
        i += 1
    return out.decode("utf-8", "replace")


class Spider(BaseSpider):
    # ================= 初始化 =================
    def init(self, extend=""):
        ext = str(extend or "").strip()
        self.site = (ext or SITE_DEFAULT).rstrip("/")
        self.headers = {"User-Agent": UA, "Referer": self.site + "/"}

    # ================= 网络 =================
    def _get(self, url):
        resp = self.net.req(url, {"timeout": TIMEOUT, "headers": dict(self.headers)})
        if resp.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (resp["error"], url))
        code = resp.get("code") or 0
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        return resp.get("content") or ""

    def _post(self, url, fields):
        body = "&".join("%s=%s" % (k, quote(str(v))) for k, v in fields.items())
        headers = dict(self.headers)
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        resp = self.net.req(url, {"timeout": TIMEOUT, "headers": headers,
                                  "method": "POST", "body": body})
        if resp.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (resp["error"], url))
        code = resp.get("code") or 0
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        return resp.get("content") or ""

    def _abs(self, url):
        url = str(url or "").strip()
        if not url:
            return ""
        if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", url) or url.startswith(("magnet:", "ed2k:", "tvbox")):
            return url
        return self.site + "/" + url.lstrip("/")

    @staticmethod
    def _img(url):
        """Java m102()：图片地址后追加 @Headers={"User-Agent": ...}。"""
        if not url:
            return ""
        return url + "@Headers=" + json.dumps({"User-Agent": UA}, ensure_ascii=False)

    # ================= 入口：分类 =================
    def homeContent(self, filter):
        html = self._get(self.site + "/")
        classes = []
        for a in _select(html, "ul#menus a"):
            name = _text(a)
            if not name or any(k in name for k in SKIP_MENU):
                continue
            href = _attr(a, "href")
            if not href:
                continue
            classes.append({"type_id": href, "type_name": name})
        result = {"class": classes}
        if filter:
            result["filters"] = {}      # Java：filter 为真时回空 filters
        return result

    # ================= 入口：分类列表 =================
    def categoryContent(self, tid, pg, filter, extend):
        n = int(str(pg or 1))
        if n == 1:
            tpl = "{cateId}"
        else:
            tpl = "{cateId}index_%d.html" % n
            if ".html" in str(tid):
                return {"list": [], "page": n, "pagecount": 1, "limit": 0, "total": 0}
        ex = extend if isinstance(extend, dict) else {}
        for k, v in ex.items():
            tpl = tpl.replace("{" + str(k) + "}", str(v))
        tpl = tpl.replace("{cateId}", str(tid or ""))
        url = tpl if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", tpl) else self.site + "/" + tpl.lstrip("/")
        items = self._parse_list(self._get(url))
        return {"list": items, "page": n, "pagecount": MAX_PAGE,
                "limit": len(items), "total": MAX_PAGE}

    def _parse_list(self, html):
        items = []
        for li in _select(html, "ul#post_container li"):
            links = _select(li, "a")
            if not links:
                continue
            href = _attr(links[0], "href")
            if not href:
                continue
            text = _text(links[0])
            if "《" in text and "》" in text:
                # Java 特判：标题带书名号时从「《」开始截断，且不取封面/简介
                items.append({"vod_id": self._abs(href), "vod_name": text[text.index("《"):],
                              "vod_pic": "", "vod_remarks": "", "vod_content": ""})
                continue
            h2 = _select(li, "h2")
            name = _text(h2[0]) if h2 else text
            img = _select(li, "img")
            pic = self._img(_attr(img[0], "src")) if img else ""
            date = _select(li, ".info_date")
            items.append({"vod_id": self._abs(href), "vod_name": name,
                          "vod_pic": pic, "vod_remarks": "",
                          "vod_content": _text(date[0]) if date else ""})
        return items

    # ================= 入口：详情 =================
    def detailContent(self, ids):
        result = []
        for vid in ids:
            url = self._abs(str(vid))
            html = self._get(url)
            title_blocks = _select(html, "div#content>div>h1")
            name = _text(title_blocks[0]) if title_blocks else ""
            pics = _select(html, "div#post_content img")
            pic = self._img(_attr(pics[0], "src")) if pics else ""
            names, values = [], []
            for a in _select(html, "div#post_content a[href^=magnet],a[href^=ed2k]"):
                href = _attr(a, "href")
                if not href:
                    continue
                title = _text(a)
                decoded = _unquote(href)
                if href.startswith("ed2k:"):
                    m = ED2K_NAME.search(decoded)
                    if m:
                        title = m.group(1)
                elif href.startswith("magnet:"):
                    m = MAGNET_DN.search(decoded)
                    if m:
                        title = m.group(2)
                names.append(re.sub(r"[$#]", "", title) or ("第%d集" % (len(names) + 1)))
                values.append(href)
            result.append({
                "vod_id": url,
                "vod_name": name,
                "vod_pic": pic,
                "vod_remarks": "",
                "vod_content": "",
                "vod_play_from": "新6V",
                "vod_play_url": "#".join("%s$%s" % (n, v) for n, v in zip(names, values)),
            })
        return {"list": result}

    # ================= 入口：播放 =================
    def playerContent(self, flag, id, vipFlags):
        raw = str(id or "")
        if raw.startswith("tvbox") or raw.startswith("ed2k:"):
            return {"url": raw, "parse": 0, "playUrl": ""}
        return {"url": raw, "parse": 1, "playUrl": "", "header": {"User-Agent": UA}}

    # ================= 入口：搜索 =================
    SEARCH_PATHS = ("/e/search/index.php", "/e/search/so.php")

    def searchContent(self, key, quick, pg="1"):
        wd = str(key or "").strip()
        n = int(str(pg or 1))
        if not wd:
            return self.page([], n, 20)
        fields = {"show": "title", "tempid": "1", "tbname": "article",
                  "mid": "1", "dopost": "search", "submit": "", "keyboard": wd}
        html, last_err = "", None
        for path in self.SEARCH_PATHS:
            try:
                html = self._post(self.site + path, fields)
                break
            except Exception as e:
                last_err = e
        if not html:
            raise RuntimeError("搜索失败: %s" % last_err)
        items = self._parse_list(html)
        return self.page(items, n, 20)
