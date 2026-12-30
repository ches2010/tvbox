"""TVBox 爬虫公共片段（每个爬虫文件自带一份，CatVodSpider 不允许本地 import）。"""
import base64
import json
import re
from urllib.parse import quote

TIMEOUT = 15000
DEFAULT_PIC = "https://inews.gtimg.com/newsapp_bt/0/13263837859/1000"
ALI_SHARE = re.compile(r"(https://www\.(alipan|aliyundrive)\.com/s/[^\"']+)")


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


VOID_TAGS = ("img", "br", "input", "meta", "link", "hr", "source")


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
    """支持逗号分组、空格后代、> 子代、:has(x) 的极简选择器。"""
    out = []
    for part in [p.strip() for p in str(selector or "").split(",") if p.strip()]:
        has = re.search(r":has\(([^)]+)\)", part)
        base = part[:has.start()] if has else part
        tokens = _sel_tokens(base)
        cur = [str(html or "")]
        for tok in tokens:
            nxt = []
            for block in cur:
                for open_tag, pos in _open_tags(block, tok):
                    nxt.append(_block(block, open_tag, pos))
            cur = nxt
            if not cur:
                break
        if has:
            cur = [b for b in cur if _select(b, has.group(1))]
        out.extend(cur)
    return out


class NetSpider:
    """self.net 的薄封装：先查 error 再查 code。"""

    def __init__(self, net):
        self.net = net

    def get(self, url, headers=None, charset=None):
        opts = {"timeout": TIMEOUT, "headers": dict(headers or {})}
        if charset:
            opts["buffer"] = 3
        resp = self.net.req(url, opts)
        if resp.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (resp["error"], url))
        code = resp.get("code") or 0
        content = resp.get("content")
        if charset and isinstance(content, (bytes, bytearray)):
            content = bytes(content).decode(charset, "replace")
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        return content or ""

    def post(self, url, fields, headers=None, charset=None):
        body = "&".join("%s=%s" % (k, quote(str(v))) for k, v in fields.items())
        h = dict(headers or {})
        h.setdefault("Content-Type", "application/x-www-form-urlencoded")
        opts = {"timeout": TIMEOUT, "headers": h, "method": "POST", "body": body}
        if charset:
            opts["buffer"] = 3
        resp = self.net.req(url, opts)
        if resp.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (resp["error"], url))
        code = resp.get("code") or 0
        content = resp.get("content")
        if charset and isinstance(content, (bytes, bytearray)):
            content = bytes(content).decode(charset, "replace")
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        return content or ""

    def json(self, url, headers=None):
        text = self.get(url, headers)
        try:
            return json.loads(text)
        except Exception:
            raise RuntimeError("JSON 解析失败: %s" % url)



try:
    from base.spider import Spider as BaseSpider
except Exception:  # 本地验证环境没有 base.spider 时兜底
    class BaseSpider:
        def page(self, items, pg, limit=20):
            st = (pg - 1) * limit
            return {"list": items[st:st + limit], "page": pg,
                    "pagecount": max(pg, (len(items) + limit - 1) // limit), "limit": len(items)}

        def proxyUrl(self, params):
            return (params or {}).get("url", "")


class Spider(BaseSpider):
    """迅雷电影天堂（Xunlei8）— xunlei8.top，磁力/ed2k 下载站。

    来源：jar/XYQ.jar → com.github.catvod.spider.Xunlei8（反编译完整）。
    - 站点根 https://xunlei8.top，请求头固定 Chrome/94 UA + Referer = 站点根；
    - homeContent：固定分类「电影&电视剧」→「list&tv」，
      filters 用 Java 里那段内置 JSON（tv/list 两套：类型/地区/年份/排序）；
    - categoryContent：URL = 站点 + "/" + "|".join([tid, 扩展1, 扩展2, 扩展3, 排序, 页码]) + "-30.html"，
      扩展键是数字（"1"~"4"），对应 Java strArr 的下标；
      条目取 `div.bc3ba`：标题 a@title、封面 img@src、副标题 `.b9b4a`、链接 a@href；
    - searchContent：站点 + /s/<关键词>.html，条目取 `div.b59a2b64df1`（h2 标题、img 封面、a 链接）；
    - detailContent：封面 `div.ba330 img@src`、标题 `div.b586afc9>h1`、
      剧集 `div.bf8243b9 li` 倒序；ed2k 用 \\|file\\|(.*?)\\|、magnet 用 (^|&)dn=([^&]*)(&|$) 取集名；
      线路名「迅雷电影天堂」；
    - playerContent：tvbox / ed2k / thunder 开头 → parse=0 直接交 App，
      其它 → parse=1 并带 UA 头（Java 同款）。
    """

    SITE = "https://xunlei8.top"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/94.0.4606.54 Safari/537.36")
    CLASS_NAMES = ["电影", "电视剧"]
    CLASS_IDS = ["list", "tv"]
    MAX_PAGE = 2147483647
    FILTERS = {
        "tv": [
            {"key": "1", "name": "类型", "value": [{"v": "0", "n": "全部"}, {"v": "科幻", "n": "科幻"},
             {"v": "悬疑", "n": "悬疑"}, {"v": "恐怖", "n": "恐怖"}, {"v": "奇幻", "n": "奇幻"},
             {"v": "喜剧", "n": "喜剧"}, {"v": "战争", "n": "战争"}, {"v": "动作", "n": "动作"},
             {"v": "动画", "n": "动画"}, {"v": "冒险", "n": "冒险"}, {"v": "爱情", "n": "爱情"},
             {"v": "武侠", "n": "武侠"}, {"v": "犯罪", "n": "犯罪"}, {"v": "惊悚", "n": "惊悚"},
             {"v": "剧情", "n": "剧情"}, {"v": "纪录片", "n": "纪录片"}, {"v": "运动", "n": "运动"},
             {"v": "历史", "n": "历史"}, {"v": "西部", "n": "西部"}, {"v": "家庭", "n": "家庭"},
             {"v": "音乐", "n": "音乐"}, {"v": "同性", "n": "同性"}]},
            {"key": "3", "name": "地区", "value": [{"v": "0", "n": "全部"}, {"v": "美国", "n": "美国"},
             {"v": "中国大陆", "n": "中国大陆"}, {"v": "韩国", "n": "韩国"}, {"v": "日本", "n": "日本"},
             {"v": "英国", "n": "英国"}, {"v": "印度", "n": "印度"}, {"v": "法国", "n": "法国"},
             {"v": "俄罗斯", "n": "俄罗斯"}, {"v": "加拿大", "n": "加拿大"}, {"v": "德国", "n": "德国"},
             {"v": "泰国", "n": "泰国"}, {"v": "西班牙", "n": "西班牙"},
             {"v": "澳大利亚", "n": "澳大利亚"}, {"v": "意大利", "n": "意大利"},
             {"v": "比利时", "n": "比利时"}, {"v": "中国台湾", "n": "中国台湾"},
             {"v": "中国香港", "n": "中国香港"}]},
            {"key": "2", "name": "年份", "value": [{"v": "0", "n": "全部"}] +
             [{"v": str(y), "n": str(y)} for y in range(2023, 2007, -1)] +
             [{"v": "更早", "n": "更早"}]},
            {"key": "4", "name": "排序", "value": [{"v": "date", "n": "默认"}, {"v": "date", "n": "最近更新"},
             {"v": "hot", "n": "精彩热播"}, {"v": "rating", "n": "高分好评"}]},
        ],
        "list": [
            {"key": "1", "name": "类型", "value": [{"v": "0", "n": "全部"}, {"v": "科幻", "n": "科幻"},
             {"v": "悬疑", "n": "悬疑"}, {"v": "恐怖", "n": "恐怖"}, {"v": "奇幻", "n": "奇幻"},
             {"v": "喜剧", "n": "喜剧"}, {"v": "战争", "n": "战争"}, {"v": "动作", "n": "动作"},
             {"v": "动画", "n": "动画"}, {"v": "冒险", "n": "冒险"}, {"v": "爱情", "n": "爱情"},
             {"v": "武侠", "n": "武侠"}, {"v": "犯罪", "n": "犯罪"}, {"v": "惊悚", "n": "惊悚"},
             {"v": "剧情", "n": "剧情"}, {"v": "纪录片", "n": "纪录片"}, {"v": "运动", "n": "运动"},
             {"v": "历史", "n": "历史"}, {"v": "西部", "n": "西部"}, {"v": "家庭", "n": "家庭"},
             {"v": "音乐", "n": "音乐"}, {"v": "同性", "n": "同性"}]},
            {"key": "3", "name": "地区", "value": [{"v": "0", "n": "全部"}, {"v": "美国", "n": "美国"},
             {"v": "中国大陆", "n": "中国大陆"}, {"v": "韩国", "n": "韩国"}, {"v": "日本", "n": "日本"},
             {"v": "英国", "n": "英国"}, {"v": "印度", "n": "印度"}, {"v": "法国", "n": "法国"},
             {"v": "俄罗斯", "n": "俄罗斯"}, {"v": "加拿大", "n": "加拿大"}, {"v": "德国", "n": "德国"},
             {"v": "泰国", "n": "泰国"}, {"v": "西班牙", "n": "西班牙"},
             {"v": "澳大利亚", "n": "澳大利亚"}, {"v": "意大利", "n": "意大利"},
             {"v": "比利时", "n": "比利时"}, {"v": "中国台湾", "n": "中国台湾"},
             {"v": "中国香港", "n": "中国香港"}]},
            {"key": "2", "name": "年份", "value": [{"v": "0", "n": "全部"}] +
             [{"v": str(y), "n": str(y)} for y in range(2023, 2007, -1)] +
             [{"v": "更早", "n": "更早"}]},
            {"key": "4", "name": "排序", "value": [{"v": "date", "n": "默认"}, {"v": "date", "n": "最近更新"},
             {"v": "hot", "n": "精彩热播"}, {"v": "rating", "n": "高分好评"}]},
        ],
    }

    def __init__(self):
        self.net = None

    def init(self, extend=""):
        pass

    def _headers(self):
        return {"User-Agent": self.UA, "Referer": self.SITE + "/"}

    def _get(self, url):
        resp = self.net.req(url, {"timeout": TIMEOUT, "headers": self._headers()})
        if resp.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (resp["error"], url))
        if (resp.get("code") or 0) >= 400:
            raise RuntimeError("HTTP %s: %s" % (resp.get("code"), url))
        return resp.get("content") or ""

    @staticmethod
    def _img(url):
        if not url:
            return ""
        return url + "@Headers=" + json.dumps({"User-Agent": Spider.UA}, ensure_ascii=False)

    @staticmethod
    def _unquote(text):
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

    # ================= 入口：分类 =================
    def homeContent(self, filter):
        result = {"class": [{"type_id": i, "type_name": n} for i, n in zip(self.CLASS_IDS, self.CLASS_NAMES)]}
        if filter:
            result["filters"] = self.FILTERS
        return result

    def categoryContent(self, tid, pg, filter, extend):
        n = int(str(pg or 1))
        ex = extend if isinstance(extend, dict) else {}
        arr = [str(tid or ""), "0", "0", "0", "date", str(n)]
        for k, v in ex.items():
            try:
                idx = int(str(k))
            except Exception:
                continue
            if 0 <= idx < len(arr) and str(v):
                arr[idx] = str(v)
        path = "|".join(arr) + "-30.html"
        url = path if path.startswith("http") else self.SITE + "/" + path.lstrip("/")
        html = self._get(url)
        items = []
        for box in _select(html, "div.bc3ba"):
            links = _select(box, "a")
            if not links:
                continue
            href = _attr(links[0], "href")
            title = _attr(links[0], "title")
            if not href:
                continue
            img = _select(box, "img")
            sub = _select(box, ".b9b4a")
            items.append({"vod_id": href if href.startswith("http") else self.SITE + href,
                          "vod_name": title or _text(links[0]),
                          "vod_pic": self._img(_attr(img[0], "src")) if img else "",
                          "vod_remarks": "", "vod_content": _text(sub[0]) if sub else ""})
        return {"list": items, "page": n, "pagecount": self.MAX_PAGE,
                "limit": len(items), "total": self.MAX_PAGE}

    # ================= 入口：搜索 =================
    def searchContent(self, key, quick, pg="1"):
        wd = str(key or "").strip()
        n = int(str(pg or 1))
        if not wd:
            return {"list": [], "page": n, "pagecount": n, "limit": 0}
        html = self._get("%s/s/%s.html" % (self.SITE, quote(wd)))
        items = []
        for box in _select(html, "div.b59a2b64df1"):
            h2 = _select(box, "h2")
            links = _select(box, "a")
            imgs = _select(box, "img")
            if not links:
                continue
            href = _attr(links[0], "href")
            if not href:
                continue
            items.append({"vod_id": href if href.startswith("http") else self.SITE + href,
                          "vod_name": _text(h2[0]) if h2 else _text(links[0]),
                          "vod_pic": self._img(_attr(imgs[0], "src")) if imgs else "",
                          "vod_remarks": ""})
        return self.page(items, n, 20)

    # ================= 入口：详情 =================
    def detailContent(self, ids):
        result = []
        for vid in ids:
            url = vid if str(vid).startswith("http") else self.SITE + str(vid)
            html = self._get(url)
            pics = _select(html, "div.ba330 img")
            pic = self._img(_attr(pics[0], "src")) if pics else ""
            titles = _select(html, "div.b586afc9>h1")
            name = _text(titles[0]) if titles else ""
            names, values = [], []
            for li in reversed(_select(html, "div.bf8243b9 li")):
                links = _select(li, "a")
                if not links:
                    continue
                href = _attr(links[0], "href")
                if not href or href.startswith("http"):
                    continue
                title = _text(links[0])
                decoded = self._unquote(href)
                if href.startswith("ed2k:"):
                    m = re.search(r"\\|file\\|(.*?)\\|", decoded)
                    if m:
                        title = m.group(1)
                elif href.startswith("magnet:"):
                    m = re.search(r"(^|&)dn=([^&]*)(&|$)", decoded)
                    if m:
                        title = m.group(2)
                names.append(re.sub(r"[$#]", "", title) or ("第%d集" % (len(names) + 1)))
                values.append(href)
            result.append({"vod_id": url, "vod_name": name, "vod_pic": pic,
                           "vod_remarks": "", "vod_content": "",
                           "vod_play_from": "迅雷电影天堂",
                           "vod_play_url": "#".join("%s$%s" % (a, b) for a, b in zip(names, values))})
        return {"list": result}

    # ================= 入口：播放 =================
    def playerContent(self, flag, id, vipFlags):
        raw = str(id or "")
        if raw.startswith(("tvbox", "ed2k", "thunder")):
            return {"url": raw, "parse": 0, "playUrl": ""}
        return {"url": raw, "parse": 1, "playUrl": "", "header": {"User-Agent": self.UA}}
