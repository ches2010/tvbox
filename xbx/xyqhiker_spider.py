"""XYQHiker 规则引擎 — Python 版（由 qist/tvbox jar/XYQ.jar 内 com.github.catvod.spider.XYQHiker 转写）。

原 jar 是 dex 打包的整包爬虫（含 37 个 spider 类），本文件只转写其中 XYQHiker 这一个：
它是一套「规则驱动」引擎，站点行为全部来自 config 里 sites[].ext 指向的规则 JSON
（仓库 XYQHiker/*.json，如 影搜.json、996影视.json），键名同时支持中文与英文两套。

转换要点（与 Java 版一一对应）：
  - 请求头预设：手机/电脑/苹果电脑/苹果手机 → MOBILE_UA / PC_UA / MAC_UA / IOS_UA，
    也支持 "键$值#键2$值2" 原始写法（Java 里按 '$' 拆对、'#' 拆项）；
  - 网页编码格式 → 非 UTF-8 时用 net.req(buffer=3) 自行 decode；
  - 截取模式 0=JSON、1=HTML(Jsoup 风格)；Jsoup 写法 1 时规则用 "&&" 链式选择器，
    0 时用 "左标记&&右标记" 文本截取或正则；
  - 手动嗅探（是否开启手动嗅探 / 手动嗅探视频链接关键词 / 过滤词）；
  - btwaf / 验证页：命中「检测中」「验证</title>」「btwaf」时带 cookie 重试一次。

已知未实现（Java 版里有，Python 版列为限制）：
  - 分析MacPlayer 的完整分支；OCR 嗅探（OCR_API）；图片代理；PushAgent / 阿里 token 分支。

用法：config.json 中 sites[].api 指向本文件，ext 可以是
  1) 规则 JSON 原文；
  2) 规则 JSON 的 URL（http/https，或 App 本地服务 http://127.0.0.1:9978/...）；
  3) 相对路径（本文件按 http://127.0.0.1:9978/<path> 处理）。
"""
import json
import re
from urllib.parse import quote, urljoin

from base.spider import Spider as BaseSpider

TIMEOUT = 15000

MOBILE_UA = "Mozilla/5.0 (Linux; Android 13; Xiaomi 13 Pro) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/113.0.5672.131 Mobile Safari/537.36"
PC_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/110.0.0.0 Safari/537.36 Edg/110.0.1587.57"
IOS_UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1"
MAC_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 20_40; rv:100.0) AppleWebKit/537.75.14 (KHTML, like Gecko) Version/15.0.0 Safari/1500"

UA_ALIAS = {
    "手机": MOBILE_UA, "mobile": MOBILE_UA, "mobile_ua": MOBILE_UA,
    "电脑": PC_UA, "pc": PC_UA, "pc_ua": PC_UA,
    "苹果电脑": MAC_UA, "mac": MAC_UA, "mac_ua": MAC_UA,
    "苹果手机": IOS_UA, "ios": IOS_UA, "ios_ua": IOS_UA,
    "浏览器": PC_UA, "chrome": PC_UA,
}

ENTITY = {"amp": "&", "lt": "<", "gt": ">", "quot": chr(34), "#39": "'", "nbsp": " "}


def _entity(name):
    low = str(name).lower()
    if low in ENTITY:
        return ENTITY[low]
    if low.startswith("#x"):
        try:
            return chr(int(low[2:], 16))
        except Exception:
            return ""
    if low.startswith("#"):
        try:
            return chr(int(low[1:]))
        except Exception:
            return ""
    return ""


def unescape(text):
    return re.sub(r"&(#x?[0-9a-fA-F]+|[a-zA-Z]{2,8});", lambda m: _entity(m.group(1)), str(text or ""))


def _strip_comments(text):
    return re.sub(r"(?m)^\s*//.*$", "", str(text or ""))


def strip_tags(html):
    html = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", str(html or ""))
    html = re.sub(r"(?s)<[^>]+>", " ", html)
    return re.sub(r"\s+", " ", unescape(html)).strip()


def attr(html, name):
    m = re.search(r"<[^>]+\s" + re.escape(name) + r"\s*=\s*[\x22\x27]([^\x22\x27]*)[\x22\x27]", str(html or ""), re.I)
    return unescape(m.group(1)) if m else ""


def _match(block, sel):
    """极简 CSS 匹配：[tag][.class|#id][[attr=val]]，tag 可省略。"""
    sel = str(sel or "").strip()
    if not sel:
        return [block]
    m = re.match(r"^([a-zA-Z][a-zA-Z0-9]*)?((?:[.#][\w-]+)*)((?:\[[^\]]+\])*)$", sel)
    if not m:
        return [block]
    tag, chain, attrs = m.group(1), m.group(2), m.group(3)
    classes = re.findall(r"\.( [\w-]+)".replace(" ", ""), chain)
    ids = re.findall(r"#([\w-]+)", chain)
    pairs = re.findall(r"\[([\w-]+)\s*(\^=|\$=|\*=|=)\s*[\x22\x27]?([^\]\x22\x27]+)[\x22\x27]?\]", attrs or "")
    if not tag and not classes and not ids:
        return [block]
    text = str(block or "")
    out = []
    if tag:
        pat = r"<" + tag + r"\b([^>]*)>(.*?)</" + tag + r">"
        for mm in re.finditer(pat, text, re.S | re.I):
            a = mm.group(1)
            if _attr_ok(a, classes, ids, pairs):
                out.append(mm.group(0))
        if not out:
            loose = r"<" + tag + r"\b[^>]*>(.*?)(?=<" + tag + r"\b|</" + tag + r">|$)"
            for mm in re.finditer(loose, text, re.S | re.I):
                if _attr_ok(mm.group(0), classes, ids, pairs):
                    out.append(mm.group(0))
    else:
        for mm in re.finditer(r"<([a-zA-Z][a-zA-Z0-9]*)\b[^>]*>", text):
            if _attr_ok(mm.group(0), classes, ids, pairs):
                out.append(_element_block(text, mm.start(), mm.group(1).lower()))
    return out


def _element_block(text, start, tag):
    """从无闭合标签的起始位置取出完整元素块（按同名标签配对）。"""
    depth = 0
    pos = start
    pat = re.compile(r"<(/?)%s\b[^>]*>" % re.escape(tag), re.I)
    while True:
        m = pat.search(text, pos)
        if not m:
            return text[start:]
        if m.group(1) == "/":
            depth -= 1
            if depth == 0:
                return text[start:m.end()]
        else:
            if not m.group(0).endswith("/>"):
                depth += 1
        pos = m.end()


def _attr_ok(a, classes, ids, pairs):
    if classes:
        cm = re.search(r"class\s*=\s*[\x22\x27]([^\x22\x27]*)[\x22\x27]", a, re.I)
        have = (cm.group(1) if cm else "").split()
        if not all(c in have for c in classes):
            return False
    if ids:
        im = re.search(r"id\s*=\s*[\x22\x27]([^\x22\x27]*)[\x22\x27]", a, re.I)
        if not im or im.group(1) not in ids:
            return False
    for k, op, v in pairs:
        vm = re.search(k + r"\s*=\s*[\x22\x27]([^\x22\x27]*)[\x22\x27]", a, re.I)
        val = vm.group(1) if vm else ""
        if op == "=" and val != v:
            return False
        if op == "^=" and not val.startswith(v):
            return False
        if op == "$=" and not val.endswith(v):
            return False
        if op == "*=" and v not in val:
            return False
    return True



def _flag(value):
    """规则里的开关：1/是/true/on 为开，0/否/false/off/空 为关。"""
    return str(value or "").strip().lower() in ("1", "是", "true", "yes", "on", "开启", "y")


def _transform(value, spec):
    """规则后缀变换：替换:a=>b、排序:关键词、!去前缀、+去后缀。"""
    value = str(value or "")
    spec = str(spec or "").strip()
    if spec.startswith("替换:"):
        pair = spec[3:]
        if "=>" in pair:
            a, b = pair.split("=>", 1)
            if a and a in value:
                value = value.replace(a, b)
            elif a and value.strip() == a:
                value = b
        return value.strip()
    if spec.startswith("排序:"):
        kw = spec[3:]
        return value if (not kw or kw in value) else ""
    if spec.startswith("不包含:"):
        kw = spec[4:].strip()
        return "" if (kw and kw in value) else value.strip()
    if spec.startswith("!"):
        p = spec[1:].strip()
        if p and value.strip().startswith(p):
            value = value.strip()[len(p):]
        return value.strip()
    if spec.startswith("+"):
        p = spec[1:].strip()
        if p and value.strip().endswith(p):
            value = value.strip()[:-len(p)]
        return value.strip()
    return value


_FILTER_NAME_KEY = {"by": "筛选排序名称", "type": "筛选类型名称", "area": "筛选地区名称",
                    "year": "筛选年份名称", "lang": "筛选语言名称"}
_FILTER_VALUE_KEY = {"by": "筛选排序替换词", "type": "筛选类型替换词", "area": "筛选地区替换词",
                     "year": "筛选年份替换词", "lang": "筛选语言替换词"}


class Spider(BaseSpider):
    # ================= 初始化 =================
    def init(self, extend=""):
        self.rule = self._load_rule(extend)
        self.name = str(self._r("规则名", "title", default="XYQHiker"))
        self.charset = self._charset(self._r("网页编码格式", "Coding_format"))
        self.headers = self._headers(self._r("请求头参数", "Headers"))
        self.sheaders = self._headers(self._r("搜索请求头参数", "SHeaders"))
        self.pic_proxy = _flag(self._r("图片是否需要代理", "PicNeedProxy"))
        self.app_ua = ""
        try:
            self.app_ua = str(self.net.getUserAgent() or "")
        except Exception:
            self.app_ua = ""
        if "User-Agent" not in self.headers and self.app_ua:
            self.headers["User-Agent"] = self.app_ua

    def _load_rule(self, extend):
        ext = str(extend or "").strip()
        if not ext:
            raise ValueError("ext 必填：规则 JSON 原文或规则文件 URL")
        if ext.startswith("{"):
            return json.loads(_strip_comments(ext))
        url = ext[2:] if ext.startswith("./") else ext
        if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", url):
            url = "http://127.0.0.1:9978/" + url.lstrip("/")
        resp = self.net.req(url, {"timeout": TIMEOUT})
        if resp.get("error"):
            raise RuntimeError("规则文件加载失败: %s" % resp["error"])
        if (resp.get("code") or 0) >= 400:
            raise RuntimeError("规则文件 HTTP %s: %s" % (resp.get("code"), url))
        return json.loads(_strip_comments(resp.get("content") or ""))

    @staticmethod
    def _charset(name):
        n = str(name or "").strip().lower()
        if not n or n in ("utf-8", "utf8"):
            return None
        return {"gbk": "gbk", "gb2312": "gb18030", "gb18030": "gb18030", "big5": "big5"}.get(n, n)

    @staticmethod
    def _headers(spec):
        out = {}
        spec = str(spec or "").strip()
        if not spec:
            return out
        if spec.lower() in UA_ALIAS:
            out["User-Agent"] = UA_ALIAS[spec.lower()]
            return out
        for item in spec.split("#"):
            item = item.strip()
            if not item:
                continue
            if "$" in item:
                k, v = item.split("$", 1)
            elif ":" in item:
                k, v = item.split(":", 1)
            else:
                continue
            k, v = k.strip(), v.strip()
            low = k.lower()
            if low in ("user-agent", "ua"):
                out["User-Agent"] = UA_ALIAS.get(v.lower(), v)
            elif low in ("cookie", "set-cookie"):
                out["Cookie"] = v
            elif low == "referer":
                out["Referer"] = v
            else:
                out[k] = v
        return out

    # ================= 网络 =================
    def _get(self, url, headers=None, post=None):
        opts = {"timeout": TIMEOUT, "headers": dict(headers or {})}
        if self.charset:
            opts["buffer"] = 3
        if post is not None:
            opts["method"] = "POST"
            opts["body"] = post
            opts["headers"].setdefault("Content-Type", "application/x-www-form-urlencoded")
        resp = self.net.req(url, opts)
        if resp.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (resp["error"], url))
        code = resp.get("code") or 0
        content = resp.get("content")
        if self.charset and isinstance(content, (bytes, bytearray)):
            content = bytes(content).decode(self.charset, "replace")
        content = content or ""
        if code < 400 and self._need_retry(content):
            cookie = self._btwaf(content)
            if cookie:
                opts["headers"]["Cookie"] = cookie
                resp = self.net.req(url, opts)
                if resp.get("error"):
                    raise RuntimeError("请求失败: %s (%s)" % (resp["error"], url))
                code = resp.get("code") or 0
                content = resp.get("content")
                if self.charset and isinstance(content, (bytes, bytearray)):
                    content = bytes(content).decode(self.charset, "replace")
                content = content or ""
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        return content

    @staticmethod
    def _need_retry(html):
        return ("btwaf" in html) or ("<title>检测中</title>" in html) or ("验证</title>" in html)

    @staticmethod
    def _btwaf(html):
        m = re.search(r"btwaf\s*=\s*([^;\x22\x27\s]+)", html)
        return "btwaf=" + m.group(1) if m else ""

    # ================= 规则取值 =================
    def _r(self, *names, **kw):
        default = kw.get("default", "")
        for n in names:
            v = self.rule.get(n)
            if v not in (None, ""):
                return v
        return default

    def _mode(self, scope):
        v = str(self._r(scope + "截取模式", scope + "_mode", default="1")).strip()
        return 0 if v == "0" else 1

    # ================= 入口：分类 =================
    def homeContent(self, filter):
        names = [x.strip() for x in str(self._r("分类名称", "class_name")).split("&") if x.strip()]
        vals = [x.strip() for x in str(self._r("分类名称替换词", "class_value")).split("&")]
        classes = [{"type_id": vals[i] if i < len(vals) else str(i + 1), "type_name": n}
                   for i, n in enumerate(names)]
        result = {"class": classes}
        filters = self._build_filters(classes)
        if filters:
            result["filters"] = filters
        return result

    def _filter_group(self, name_key, value_key, key):
        names = [x.strip() for x in str(self._r(name_key)).split("&") if x.strip()]
        vals = [x.strip() for x in str(self._r(value_key)).split("&")]
        if not names:
            return None
        items = []
        for i, n in enumerate(names):
            v = vals[i] if i < len(vals) else n
            if v == "*":
                continue
            items.append({"n": n, "v": v})
        if not items:
            return None
        return {"key": key, "name": self._filter_name(key), "init": items[0]["v"], "value": items}

    @staticmethod
    def _filter_name(key):
        return {"type": "类型", "area": "地区", "year": "年份", "lang": "语言", "by": "排序"}.get(key, key)

    def _build_filters(self, classes):
        out = {}
        for c in classes:
            groups = []
            for key in ("by", "type", "area", "year", "lang"):
                g = self._filter_group(_FILTER_NAME_KEY[key], _FILTER_VALUE_KEY[key], key)
                if g:
                    groups.append(g)
            sub_names = str(self._r("筛选子分类名称"))
            sub_vals = str(self._r("筛选子分类替换词"))
            nsegs = [s for s in sub_names.split("||") if s.strip()]
            vsegs = sub_vals.split("||")
            for gi, seg in enumerate(nsegs):
                items = [x.strip() for x in seg.split("&") if x.strip()]
                vseg = vsegs[gi] if gi < len(vsegs) else ""
                vitems = [x.strip() for x in vseg.split("&")]
                vals = [{"n": n, "v": vitems[i] if i < len(vitems) else n} for i, n in enumerate(items)]
                if vals:
                    groups.append({"key": "sub%d" % gi, "name": "筛选%d" % (gi + 1),
                                   "init": vals[0]["v"], "value": vals})
            if groups:
                out[c["type_id"]] = groups
        return out

    # ================= 入口：首页推荐 =================
    def homeVideoContent(self):
        if not _flag(self._r("是否开启获取首页数据", "firstpage")):
            return {"list": []}
        url = str(self._r("首页推荐链接")).strip()
        if not url:
            return {"list": []}
        return {"list": self._parse_list(self._get(url, self.headers), "首页")}

    # ================= 入口：分类列表 =================
    def categoryContent(self, tid, pg, filter, extend):
        n = int(str(pg or 1))
        start = int(str(self._r("分类起始页码", default="1")) or 1)
        page = max(1, n - 1 + start)
        ex = extend if isinstance(extend, dict) else {}
        url = self._fill(str(self._r("分类链接", "class_url")), tid, page, ex)
        items = self._parse_list(self._get(url, self.headers), "分类")
        return self.page(items, n, 20)

    def _fill(self, tpl, tid, page, ex):
        # [firstPage=URL]：首页（起始页）直接使用指定地址
        m = re.search(r"\[firstPage=([^\]]+)\]", tpl)
        if m:
            if page == int(str(self._r("分类起始页码", default="1")) or 1):
                return self._subst(m.group(1), tid, page, ex)
            tpl = tpl[:m.start()] + tpl[m.end():]
        return self._subst(tpl, tid, page, ex)

    def _subst(self, tpl, tid, page, ex):
        mapping = {
            "{cateId}": str(tid or ""), "{tid}": str(tid or ""),
            "{catePg}": str(page), "{page}": str(page),
            "{by}": str(ex.get("by") or ""), "{order}": str(ex.get("by") or ""),
            "{area}": str(ex.get("area") or ""), "{year}": str(ex.get("year") or ""),
            "{lang}": str(ex.get("lang") or ""), "{type}": str(ex.get("type") or ""),
            "{SearchPg}": str(page), "{searchPg}": str(page),
        }
        for k, v in mapping.items():
            tpl = tpl.replace(k, quote(v) if v and k not in ("{catePg}", "{page}") else v)
        return tpl

    # ================= 入口：搜索 =================
    def searchContent(self, key, quick, pg):
        wd = str(key or "").strip()
        n = int(str(pg or 1))
        if not wd:
            return self.page([], n, 20)
        tpl = str(self._r("搜索链接", "search_url"))
        url, method = (tpl.split(";")[0], "POST") if tpl.lower().endswith(";post") else (tpl, "GET")
        if "{wd}" in url:
            url = url.replace("{wd}", quote(wd))
        elif method == "GET":
            url = url + ("&" if "?" in url else "?") + "wd=" + quote(wd)
        if "{SearchPg}" in url or "{searchPg}" in url:
            url = url.replace("{SearchPg}", str(n)).replace("{searchPg}", str(n))
        elif method == "GET" and n > 1:
            url = self._append_page(url, n)
        headers = self.sheaders or self.headers
        if method == "GET":
            body = self._get(url, headers)
        else:
            post = str(self._r("POST请求数据", "sea_PtBody")).replace("{wd}", quote(wd)).replace("{pageNum}", str(n))
            body = self._get(url, headers, post)
        items = self._parse_list(body, "搜索")
        return self.page(items, n, 20)

    @staticmethod
    def _append_page(url, n):
        if re.search(r"page/\d+", url):
            return re.sub(r"page/\d+", "page/%d" % n, url)
        if re.search(r"[?&]pg=\d+", url):
            return re.sub(r"([?&]pg=)\d+", lambda m: m.group(1) + str(n), url)
        return url + ("&" if "?" in url else "?") + "pg=%d" % n

    # ================= 入口：详情 =================
    def detailContent(self, ids):
        result = []
        for vid in ids:
            url = self._abs(str(vid))
            result.append(self._detail(url, self._get(url, self.headers)))
        return {"list": result}

    def _detail(self, url, html):
        vod = {
            "vod_id": url,
            "vod_name": self._marker(html, self._r("名称详情", "标题详情")) or unescape(self._og(html, "og:title")),
            "vod_pic": self._proxy(self._marker(html, self._r("封面详情")) or self._abs(self._og(html, "og:image"))),
            "type_name": self._marker(html, self._r("类型详情", "proj_cate")),
            "vod_year": self._marker(html, self._r("年代详情", "proj_year")),
            "vod_area": self._marker(html, self._r("地区详情", "proj_area")),
            "vod_actor": self._marker(html, self._r("演员详情", "proj_actor")),
            "vod_director": self._marker(html, self._r("导演详情")),
            "vod_content": self._marker(html, self._r("简介详情", "proj_plot")),
            "vod_remarks": "",
        }
        tab_rule = str(self._r("线路列表数组规则", "tab_arr_rule"))
        tab_title = str(self._r("线路标题", "tab_title"))
        list_rule = str(self._r("播放列表数组规则", "list_arr_rule"))
        epi_rule = str(self._r("选集列表数组规则", "epi_arr_rule"))
        epi_title = str(self._r("选集标题", "epi_title"))
        epi_url = str(self._r("选集链接", "epi_url"))
        prefix = str(self._r("选集链接加前缀", "epiurl_prefix"))
        suffix = str(self._r("选集链接加后缀", "epiurl_suffix"))
        reverse = _flag(self._r("是否反转选集序列", "epi_reverse"))

        tabs = self.select(html, tab_rule) if tab_rule else [html]
        if not tabs:
            tabs = [html]
        froms, urls = [], []
        for i, block in enumerate(tabs):
            name = ""
            if tab_rule and tab_title:
                name = re.sub(r"[$#]", "", self.extract(block, tab_title).strip())
                if len(name) > 20:
                    name = ""
            name = name or ("线路%d" % (i + 1))
            eps = self.select(block, list_rule) if list_rule else [block]
            if epi_rule:
                items = []
                for ep in eps:
                    items.extend(self.select(ep, epi_rule))
                eps = items
            names, values = [], []
            for ep in eps:
                t = re.sub(r"[$#]", "", self.extract(ep, epi_title).strip())
                u = self.extract(ep, epi_url)
                if not u:
                    continue
                names.append(t or ("第%d集" % (len(names) + 1)))
                u = str(u).strip()
                if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", u):
                    values.append(u + suffix)
                elif prefix:
                    values.append(prefix + u + suffix)
                else:
                    values.append(self._abs(u) + suffix)
            if reverse:
                names.reverse()
                values.reverse()
            if values:
                froms.append(name)
                urls.append("#".join("%s$%s" % (nm, v) for nm, v in zip(names, values)))
        if not froms:
            vod["msg"] = "未解析到播放列表"
        vod["vod_play_from"] = "$$$".join(froms)
        vod["vod_play_url"] = "$$$".join(urls)
        return vod

    # ================= 入口：播放 =================
    def playerContent(self, flag, id, vipFlags):
        raw = str(id or "")
        if _flag(self._r("链接是否直接播放", "force_play")):
            url = (str(self._r("直接播放链接加前缀", "play_prefix")) + self._abs(raw)
                   + str(self._r("直接播放链接加后缀", "play_suffix")))
            header = self._headers(self._r("直接播放直链视频请求头", "play_header"))
            return {"parse": 0, "url": url, "header": header} if header else {"parse": 0, "url": url}

        url = self._abs(raw)
        html = self._get(url, self.headers)
        if _flag(self._r("分析MacPlayer", "Anal_MacPlayer")):
            m = re.search(r"MacPlayerConfig\.player_list[\W\S]*?=([\W\S]*?),MacPlayerConfig\.downer_list", html)
            if m:
                try:
                    data = json.loads(m.group(1).replace("'", '"'))
                    for it in (data if isinstance(data, list) else []):
                        u = it.get("url") or it.get("play_url")
                        if u:
                            return {"parse": 0, "url": u, "header": {"Referer": url}}
                except Exception:
                    pass
        if _flag(self._r("是否开启手动嗅探", "ManualSniffer", default="1")):
            keys = [k for k in str(self._r("手动嗅探视频链接关键词", "VideoFormat",
                                           default=".m3u8#.mp4#.flv#video/tos#.mp3#.m4a")).split("#") if k]
            filters = [k for k in str(self._r("手动嗅探视频链接过滤词", "VideoFilter",
                                              default="=http#.html")).split("#") if k]
            found = self._sniff(html, url, keys, filters)
            if found:
                return {"parse": 0, "url": found, "header": {"Referer": url}}
        return {"parse": 0, "msg": "未嗅探到播放地址"}

    def _sniff(self, html, referer, keys, filters):
        candidates = []
        for m in re.finditer(r"[\x22\x27](https?://[^\x22\x27\s<>]+|/[^\x22\x27\s<>]+)[\x22\x27]", html):
            candidates.append(m.group(1))
        for m in re.finditer(r"url\s*=\s*[\x22\x27]?([^\x22\x27\s<>]+)", html):
            candidates.append(m.group(1))
        best = None
        for c in candidates:
            if not c.startswith("http"):
                c = urljoin(referer, c)
            if not any(k in c for k in keys):
                continue
            if any(f in c for f in filters):
                continue
            score = 3 if ".m3u8" in c else (2 if (".mp4" in c or ".flv" in c) else 1)
            if best is None or score > best[0]:
                best = (score, c)
        return best[1] if best else None

    # ================= 列表解析 =================
    def _parse_list(self, html, scope):
        if self._mode(scope) == 0:
            return self._parse_json_list(html, scope)
        arr = str(self._r(scope + "列表数组规则", scope + "_arr_rule"))
        blocks = self.select(html, arr) if arr else [html]
        if scope == "首页":
            sub = str(self._r("首页片单列表数组规则"))
            if sub:
                out = []
                for b in blocks:
                    out.extend(self.select(b, sub))
                blocks = out
        prefix = str(self._r(scope + "片单链接加前缀", scope + "_prefix", default=""))
        suffix = str(self._r(scope + "片单链接加后缀", scope + "_suffix", default=""))
        items, seen = [], set()
        for b in blocks:
            name = self.extract(b, self._r(scope + "片单标题", scope + "_title"))
            link = self.extract(b, self._r(scope + "片单链接", scope + "_url"))
            if not name or not link:
                continue
            link = str(link).strip()
            if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", link):
                vid = link + suffix
            elif prefix:
                vid = prefix + link + suffix
            else:
                vid = self._abs(link) + suffix
            if vid in seen:
                continue
            seen.add(vid)
            items.append({
                "vod_id": vid,
                "vod_name": self._clean(name),
                "vod_pic": self._proxy(self.extract(b, self._r(scope + "片单图片", scope + "_pic"))),
                "vod_remarks": self._clean(self.extract(b, self._r(scope + "片单副标题", scope + "_subtitle"))),
            })
        return items

    def _parse_json_list(self, html, scope):
        try:
            data = json.loads(_strip_comments(html))
        except Exception:
            raise RuntimeError("%s：JSON 解析失败" % scope)
        arr = str(self._r(scope + "列表数组规则", scope + "_arr_rule"))
        node = data
        for part in [p for p in str(arr).split(".") if p]:
            if isinstance(node, list) and part.isdigit():
                node = node[int(part)] if int(part) < len(node) else None
            elif isinstance(node, dict) and part in node:
                node = node[part]
            else:
                raise RuntimeError("%s：JSON 路径 %s 不存在" % (scope, arr))
        if isinstance(node, dict):
            node = [node]
        if not isinstance(node, list):
            raise RuntimeError("%s：JSON 列表不是数组" % scope)
        prefix = str(self._r(scope + "片单链接加前缀", scope + "_prefix", default=""))
        suffix = str(self._r(scope + "片单链接加后缀", scope + "_suffix", default=""))
        items = []
        for it in node:
            if not isinstance(it, dict):
                continue
            name = self._json_get(it, self._r(scope + "片单标题", scope + "_title"))
            link = self._json_get(it, self._r(scope + "片单链接", scope + "_url"))
            if not name or not link:
                continue
            link = str(link)
            if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", link):
                pass
            elif prefix:
                link = prefix + link + suffix
            else:
                link = self._abs(link) + suffix
            items.append({
                "vod_id": link,
                "vod_name": self._clean(name),
                "vod_pic": self._proxy(self._json_get(it, self._r(scope + "片单图片", scope + "_pic"))),
                "vod_remarks": self._clean(self._json_get(it, self._r(scope + "片单副标题", scope + "_subtitle"))),
            })
        return items

    @staticmethod
    def _json_get(obj, path):
        path = str(path or "").strip()
        if not path:
            return ""
        cur = obj
        for part in [p for p in path.split(".") if p]:
            if isinstance(cur, dict) and part in cur:
                cur = cur[part]
            elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
                cur = cur[int(part)]
            else:
                return ""
        return cur if isinstance(cur, (str, int, float)) else ""

    # ================= 选择器 / 取值 =================
    def select(self, html, rule):
        blocks = [html]
        for seg in self._split_rule(rule):
            seg = seg.strip()
            if not seg:
                continue
            if seg.isdigit():
                blocks = [blocks[int(seg)]] if int(seg) < len(blocks) else []
                continue
            blocks = self._select_one(blocks, seg)
            if not blocks:
                return []
        return blocks

    @staticmethod
    def _split_rule(rule):
        rule = str(rule or "")
        if "&&" in rule:
            return rule.split("&&")
        if "＆＆" in rule:
            return rule.split("＆＆")
        return [rule] if rule else []

    def _select_one(self, blocks, sel):
        has_m = re.search(r":has\(([^)]+)\)", sel)
        if has_m:
            base, inner = sel[:has_m.start()], has_m.group(1)
            out = []
            for b in blocks:
                for frag in (self._select_one([b], base) if base else [b]):
                    if self._select_one([frag], inner):
                        out.append(frag)
            return out
        not_m = re.search(r":not\(([^)]+)\)", sel)
        if not_m:
            base, inner = sel[:not_m.start()], not_m.group(1)
            out = []
            for b in blocks:
                for frag in (self._select_one([b], base) if base else [b]):
                    if not self._select_one([frag], inner):
                        out.append(frag)
            return out
        con_m = re.search(r":contains\(([^)]+)\)", sel)
        if con_m:
            base, text = sel[:con_m.start()], con_m.group(1)
            out = []
            for b in blocks:
                for frag in (self._select_one([b], base) if base else [b]):
                    if text in strip_tags(frag):
                        out.append(frag)
            return out
        out = []
        for b in blocks:
            out.extend(_match(b, sel))
        return out

    def extract(self, block, rule):
        """取值：支持 "&&" 链、"||" 多备选、",N" 索引、[替换:a=>b]、[排序:x]、!去前缀。"""
        rule = str(rule or "").strip()
        if not rule:
            return ""
        for alt in rule.split("||"):
            v = self._extract_chain(block, alt.strip())
            if v:
                return v
        return ""

    def _extract_chain(self, block, rule):
        cur, value = block, ""
        for seg in self._split_rule(rule):
            seg = seg.strip()
            if not seg:
                continue
            transforms = re.findall(r"\[([^\]]+)\]", seg)
            seg = re.sub(r"\[[^\]]+\]", "", seg).strip()
            idx = None
            m = re.search(r",(-?\d+)$", seg)
            if m:
                idx = int(m.group(1))
                seg = seg[:m.start()].strip()
            lit = ""
            pm = re.match(r"^([\x22\x27]?)([^\x22\x27+]+)\1\+(.+)$", seg)
            if pm and not seg.lower().startswith(("text", "href", "src")):
                lit, seg = pm.group(2), pm.group(3).strip()
            low = seg.lower()
            if low in ("text", "texts", "alltext"):
                value = strip_tags(cur)
            elif low == "html":
                value = cur
            elif low.startswith("attr:"):
                value = attr(cur, seg[5:])
            elif low in ("href", "src", "class", "title", "alt", "id", "name", "value",
                         "data-original", "data-src", "data-echo", "style"):
                value = attr(cur, seg)
            elif seg.isdigit():
                blocks = _match(cur, seg)
                cur = blocks[idx] if idx is not None and -len(blocks) <= idx < len(blocks) and blocks else (blocks[0] if blocks else cur)
            else:
                blocks = self._select_one([cur], seg)
                if idx is not None and blocks:
                    if -len(blocks) <= idx < len(blocks):
                        cur = blocks[idx]
                elif blocks:
                    cur = blocks[0]
            for t in transforms:
                value = _transform(value, t)
            if lit:
                value = lit + value
        return (value or "").strip()

    def _marker(self, html, rule):
        rule = str(rule or "").strip()
        if not rule:
            return ""
        segs = self._split_rule(rule)
        if len(segs) >= 2:
            left, right = segs[0].strip(), segs[1].strip()
            out = []
            for m in re.finditer(re.escape(left), html):
                pos = m.end()
                m2 = re.search(re.escape(right), html[pos:]) if right else None
                out.append(html[pos:pos + m2.start()] if m2 else html[pos:pos + 200])
            return self._clean(" ".join(x for x in out if x.strip()))
        try:
            m = re.search(rule, html, re.S)
            if m:
                return self._clean(m.group(1) if m.groups() else m.group(0))
        except Exception:
            pass
        return ""

    @staticmethod
    def _og(html, prop):
        m = re.search(r"<[^>]+(?:property|name)=[\x22\x27]%s[\x22\x27][^>]+content=[\x22\x27]([^\x22\x27]*)"
                      % re.escape(prop), html, re.I)
        if not m:
            m = re.search(r"<[^>]+content=[\x22\x27]([^\x22\x27]*)[\x22\x27][^>]+(?:property|name)=[\x22\x27]%s"
                          % re.escape(prop), html, re.I)
        return unescape(m.group(1)) if m else ""

    def _proxy(self, pic):
        pic = self._abs(pic) if pic else ""
        if not pic or not self.pic_proxy:
            return pic
        try:
            return str(self.proxyUrl({"url": pic}))
        except Exception:
            return pic

    def _abs(self, url):
        url = str(url or "").strip()
        if not url or url.startswith(("data:", "clan://")):
            return url
        if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", url):
            return url
        base = str(self._r("首页推荐链接")) or str(self._r("分类链接")).split("{")[0]
        if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", base):
            return url
        return urljoin(base, url)

    @staticmethod
    def _clean(text):
        t = unescape(str(text or ""))
        t = re.sub(r"&[a-zA-Z]{1,10};", "", t)
        t = re.sub(r"<[^>]*>", "", t)
        return re.sub(r"\s+", " ", t).strip()
