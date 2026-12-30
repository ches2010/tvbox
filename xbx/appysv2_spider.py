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


# ================= AppYsV2 常量（全部由 JZU.d 解出） =================
PARSE_PATTERNS = [
    r"player=new",
    r'<div id="video"',
    r'<div id="[^"]*?player"',
    r"//视频链接",
    r"HlsJsPlayer\(",
    r'<iframe[\s\S]*?src="[^"]+?"',
    r'<video[\s\S]*?src="[^"]+?"',
]
RE_URL_PARAM = r".*(url|v|vid|php\?id)="
RE_HOST = r"https?://[^/]*"
RE_API_VOD_SLASH = r"api\.php/.*?/vod"
RE_API_VOD_DOT = r"api\.php/.+?\.vod"

WD_SITES = ["esellauto", "1.14.63.101", "zjys", "dcd", "lxue", "weetai.cn", "haokanju1",
            "fit:8", "zjj.life", "love9989", "8d8q", "lk.pxun", "hgyx", "521x5", "lxyyy",
            "0818tv", "diyoui", "diliktv", "ppzhu", "aitesucai", "zz.ci", "chxjon",
            "watchmi", "vipbp", "bhtv", "xfykl"]

MEDIA_RE = re.compile(r"\.(m3u8|mp4|flv|mkv|avi|ts|mov|wmv)(\?|$)", re.I)


def is_video_format(url):
    """Java C0282.m1117：判断是否已是可播媒体地址。"""
    url = str(url or "")
    return bool(MEDIA_RE.search(url)) or ("m3u8" in url) or ("mp4" in url)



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
    """AppYsV2 — 苹果CMS「appys」API 采集爬虫（官方资源站）。

    来源：jar/XYQ.jar → com.github.catvod.spider.AppYsV2（反编译完整）。
    ext 用 ### 分隔，第 1 段是 API 根（Java: init → f35 = str.split("###")，m41() 取 f35[0]）。

    按 API 根形态走不同分支（Java m38/m44/m48/m49/m50/m52/m53）：
      - 含 api.php/app 或 xgapp：搜索 search?text=、分类 video?tid=、详情 video_detail?id=、
        首页 index_video?token=；UA = Dart/2.14 (dart:io)；dijiaxia/1010dy 有固定站点根；
      - 含 .vod：搜索 ?wd=、分类 ?type=、详情 /detail?vod_id=、首页 /types；UA = okhttp/4.1.0；
        iopenyun.com 特殊：分类 /list?type=、详情 /detailID?vod_id=；
      - 含 api.php/.../vod：搜索 ?ac=list&wd=（WD_SITES 里的站点）或 ?ac=list&zm=；
      - 含 zsb/fkxs/xays/xcys/szys/dxys/yts/qnys：UA = Dart/2.15 (dart:io)；
      - 其它：UA = Dalvik/2.1.0。
    列表/详情统一取 list / data.list / data。分类 URL 里 #PN# 换页码，
    筛选class/筛选area/筛选lang/筛选year/排序 用 extend 替换。
    homeContent 跳过「伦理/情色/福利」（Java m45）。
    playerContent：先用详情阶段记录的解析接口逐个试（Java m42），命中返回 parse=1 + playUrl；
    地址本身可播则 parse=0，否则 parse=1 交 App 嗅探。
    """

    UA_DART214 = "Dart/2.14 (dart:io)"
    UA_DART215 = "Dart/2.15 (dart:io)"
    UA_OKHTTP = "okhttp/4.1.0"
    UA_DALVIK = "Dalvik/2.1.0"
    SKIP_CLASS = ("伦理", "情色", "福利")

    def __init__(self):
        self.net = None
        self.apis = []
        self.parse_map = {}

    def init(self, extend=""):
        self.apis = [x for x in str(extend or "").split("###")]
        self.parse_map = {}

    def _api(self):
        return self.apis[0].strip() if self.apis else ""

    def _ua(self, url):
        url = str(url or "")
        if "api.php/app" in url or "xgapp" in url or "freekan" in url:
            return self.UA_DART214
        if any(k in url for k in ("zsb", "fkxs", "xays", "xcys", "szys", "dxys", "ytys", "qnys")):
            return self.UA_DART215
        if ".vod" in url:
            return self.UA_OKHTTP
        return self.UA_DALVIK

    def _get(self, url):
        resp = self.net.req(url, {"timeout": TIMEOUT, "headers": {"User-Agent": self._ua(url)}})
        if resp.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (resp["error"], url))
        if (resp.get("code") or 0) >= 400:
            raise RuntimeError("HTTP %s: %s" % (resp.get("code"), url))
        return resp.get("content") or ""

    def _get_json(self, url):
        try:
            return json.loads(self._get(url))
        except Exception:
            raise RuntimeError("JSON 解析失败: %s" % url)

    # ================= URL 拼装 =================
    def _search_url(self, api, wd):
        if ".vod" in api:
            return (api + "/list?wd=" + wd + "&page=") if "iopenyun.com" in api else (api + "?wd=" + wd + "&page=")
        if "api.php/app" in api or "xgapp" in api:
            return api + "search?text=" + wd + "&pg="
        if re.search(RE_API_VOD_SLASH, api):
            if any(k in api for k in WD_SITES):
                return api + "?ac=list&wd=" + wd + "&page="
            return api + "?ac=list&zm=" + wd + "&page="
        return ""

    def _cat_prefix(self, api):
        if "api.php/app" in api or "xgapp" in api:
            if "dijiaxia" in api:
                return "http://www.dijiaxia.com/api.php/app/" + "video?tid="
            return api + "video?tid="
        if ".vod" not in api:
            return api + "?ac=list&class="
        if "iopenyun.com" in api:
            return api + "/list?type="
        return api + "?type="

    def _cat_suffix(self, api):
        if "api.php/app" in api or "xgapp" in api:
            return "&class=筛选class&area=筛选area&lang=筛选lang&year=筛选year&limit=18&pg=#PN#"
        if ".vod" in api:
            return "&class=筛选class&area=筛选area&lang=筛选lang&year=筛选year&by=排序&limit=18&page=#PN#"
        return "&page=#PN#&area=筛选area&type=筛选class&start=筛选year"

    def _home_url(self, api):
        if "api.php/app" in api or "xgapp" in api:
            return api + "nav?token="
        if ".vod" not in api:
            return ""
        return (api + "/list?type") if "iopenyun.com" in api else (api + "/types")

    def _detail_prefix(self, api):
        if "api.php/app" not in api and "xgapp" not in api:
            if ".vod" not in api:
                return ""
            return (api + "/detailID?vod_id=") if "iopenyun.com" in api else (api + "/detail?vod_id=")
        if "dijiaxia" in api:
            return "https://www.dijiaxia.com/api.php/app/" + "video_detail?id="
        if "1010dy" in api:
            return "http://www.1010dy.cc/api.php/app/" + "video_detail?id="
        return api + "video_detail?id="

    def _rank_url(self, api):
        if "api.php/app" in api or "xgapp" in api:
            return api + "index_video?token="
        if ".vod" not in api:
            return ""
        return api + "/vodPhbAll"

    @staticmethod
    def _fill_category(api, tid, pg, extend):
        ex = extend if isinstance(extend, dict) else {}
        url = Spider._cat_prefix(api) + str(tid) + Spider._cat_suffix(api)
        url = url.replace("#PN#", str(pg))
        for key, ext_key in (("筛选class", "class"), ("筛选area", "area"), ("筛选lang", "lang"),
                             ("筛选year", "year"), ("排序", "by")):
            url = url.replace(key, str(ex.get(ext_key) or ""))
        return url

    # ================= 工具 =================
    @staticmethod
    def _collect_arrays(obj, key, out):
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k == key and isinstance(v, list):
                    out.append(v)
                elif isinstance(v, (dict, list)):
                    Spider._collect_arrays(v, key, out)
        elif isinstance(obj, list):
            for v in obj:
                if isinstance(v, (dict, list)):
                    Spider._collect_arrays(v, key, out)
        return out

    @staticmethod
    def _pick_list(data):
        if isinstance(data.get("list"), list):
            return data["list"]
        d = data.get("data")
        if isinstance(d, dict) and isinstance(d.get("list"), list):
            return d["list"]
        if isinstance(d, list):
            return d
        return []

    @staticmethod
    def _join(values):
        return ",".join(str(v) for v in values if v is not None)

    @staticmethod
    def _filter_text(type_extend):
        if not isinstance(type_extend, dict):
            return ""
        out = ""
        for key in ("class", "area", "lang", "year"):
            val = type_extend.get(key)
            if isinstance(val, list):
                val = ",".join(str(x) for x in val)
            if val:
                out += "筛选" + key + "+全部=+" + str(val).replace(",", "+") + "\n"
        return out

    # ================= 入口：分类 =================
    def homeContent(self, filter):
        api = self._api()
        url = self._home_url(api)
        classes = []
        if not url:
            for part in self._filter_text(None).split("\n")[0].split("+")[1:]:
                seg = part.strip().split("=")
                if len(seg) >= 2:
                    classes.append({"type_name": seg[0].strip(), "type_id": seg[1].strip()})
        else:
            try:
                data = self._get_json(url)
            except Exception:
                data = {}
            for item in self._pick_list(data):
                if not isinstance(item, dict):
                    continue
                name = str(item.get("type_name") or "")
                if not name or name in self.SKIP_CLASS:
                    continue
                classes.append({"type_id": str(item.get("type_id") or ""), "type_name": name})
        result = {"class": classes}
        if filter:
            result["filters"] = {}
        return result

    def categoryContent(self, tid, pg, filter, extend):
        n = int(str(pg or 1))
        url = self._fill_category(self._api(), tid, n, extend)
        data = self._get_json(url)
        pagecount = 0
        for key in ("totalpage", "pagecount"):
            if isinstance(data.get(key), int):
                pagecount = data[key]
                break
        if not pagecount:
            d = data.get("data") if isinstance(data.get("data"), dict) else {}
            total, limit = d.get("total"), d.get("limit")
            if isinstance(total, int) and isinstance(limit, int) and limit:
                pagecount = total // limit if total % limit == 0 else total // limit + 1
        items = []
        for it in self._pick_list(data):
            if not isinstance(it, dict):
                continue
            items.append({"vod_id": str(it.get("vod_id") or it.get("id") or ""),
                          "vod_name": str(it.get("vod_name") or it.get("name") or ""),
                          "vod_pic": str(it.get("vod_pic") or it.get("img_url") or ""),
                          "vod_remarks": str(it.get("vod_remarks") or it.get("state") or "")})
        return {"list": items, "page": n, "pagecount": pagecount or n,
                "limit": len(items), "total": pagecount or n}

    # ================= 入口：首页推荐 =================
    def homeVideoContent(self):
        api = self._api()
        url = self._rank_url(api)
        fallback = not url
        if fallback:
            url = self._cat_prefix(api) + "movie&page=1&area=&type=&start="
        try:
            data = self._get_json(url)
        except Exception:
            return {"list": []}
        items = []
        if fallback:
            for it in (data.get("data") if isinstance(data.get("data"), list) else []):
                if isinstance(it, dict):
                    items.append({"vod_id": str(it.get("nextlink") or ""),
                                  "vod_name": str(it.get("title") or ""),
                                  "vod_pic": str(it.get("pic") or ""),
                                  "vod_remarks": str(it.get("state") or "")})
        else:
            arrays = self._collect_arrays(data, "vlist") or self._collect_arrays(data, "vod_list")
            seen = set()
            for arr in arrays:
                for it in arr:
                    if not isinstance(it, dict):
                        continue
                    vid = str(it.get("vod_id") or "")
                    if not vid or vid in seen:
                        continue
                    seen.add(vid)
                    items.append({"vod_id": vid, "vod_name": str(it.get("vod_name") or ""),
                                  "vod_pic": str(it.get("vod_pic") or ""),
                                  "vod_remarks": str(it.get("vod_remarks") or "")})
        return {"list": items}

    # ================= 入口：搜索 =================
    def searchContent(self, key, quick, pg="1"):
        wd = str(key or "").strip()
        n = int(str(pg or 1))
        if not wd:
            return {"list": [], "page": n, "pagecount": n, "limit": 0}
        url = self._search_url(self._api(), quote(wd))
        if not url:
            return {"list": [], "page": n, "pagecount": n, "limit": 0}
        data = self._get_json(url + str(n))
        items = []
        for it in self._pick_list(data):
            if not isinstance(it, dict):
                continue
            items.append({"vod_id": str(it.get("vod_id") or ""),
                          "vod_name": str(it.get("vod_name") or ""),
                          "vod_pic": str(it.get("vod_pic") or ""),
                          "vod_remarks": str(it.get("vod_remarks") or "")})
        return self.page(items, n, 20)

    # ================= 入口：详情 =================
    def _record_parse(self, line, parse_api):
        if not parse_api:
            return
        self.parse_map.setdefault(line, [])
        if parse_api not in self.parse_map[line]:
            self.parse_map[line].append(parse_api)

    def _fill_common(self, vod, info, raw_vid):
        vod["vod_id"] = str(info.get("vod_id") or raw_vid)
        vod["vod_name"] = str(info.get("vod_name") or "")
        vod["vod_pic"] = str(info.get("vod_pic") or "")
        vod["type_name"] = str(info.get("vod_class") or "")
        vod["vod_year"] = str(info.get("vod_year") or "")
        vod["vod_area"] = str(info.get("vod_area") or "")
        vod["vod_remarks"] = str(info.get("vod_remarks") or "")
        vod["vod_actor"] = str(info.get("vod_actor") or "")
        vod["vod_director"] = str(info.get("vod_director") or "")
        vod["vod_content"] = str(info.get("vod_content") or "")

    def _episodes(self, vod, info, raw_vid):
        names, urls = [], []
        for ep in (info.get("vod_play_list") or []):
            if not isinstance(ep, dict):
                continue
            name = str(ep.get("code") or "").strip() or str(ep.get("name") or "").strip()
            url = str(ep.get("url") or "")
            if not url:
                continue
            names.append(name or ("第%d集" % (len(names) + 1)))
            urls.append(url)
            self._record_parse(name, str(ep.get("parse_api") or "").strip())
        vod["vod_play_from"] = "$$$".join(names)
        vod["vod_play_url"] = "$$$".join(urls)

    def detailContent(self, ids):
        api = self._api()
        result = []
        for vid in ids:
            data = self._get_json(self._detail_prefix(api) + str(vid))
            vod = {"vod_id": str(vid), "vod_name": "", "vod_pic": "", "type_name": "",
                   "vod_year": "", "vod_area": "", "vod_remarks": "", "vod_actor": "",
                   "vod_director": "", "vod_content": "", "vod_play_from": "", "vod_play_url": ""}
            d = data.get("data") if isinstance(data.get("data"), dict) else {}
            if "api.php/app/" in api:
                self._fill_common(vod, d, str(vid))
                self._episodes(vod, d, str(vid))
            elif ".vod" in api:
                self._fill_common(vod, d, str(vid))
                if not vod["vod_name"]:
                    vod["vod_name"] = str(d.get("title") or "")
                if not vod["vod_pic"]:
                    vod["vod_pic"] = str(d.get("img_url") or "")
                if isinstance(d.get("type"), list):
                    vod["type_name"] = self._join(d["type"])
                if isinstance(d.get("area"), list):
                    vod["vod_area"] = self._join(d["area"])
                if isinstance(d.get("actor"), list):
                    vod["vod_actor"] = self._join(d["actor"])
                if isinstance(d.get("director"), list):
                    vod["vod_director"] = self._join(d["director"])
                if not vod["vod_remarks"]:
                    vod["vod_remarks"] = str(d.get("trunk") or d.get("state") or "")
                if not vod["vod_content"]:
                    vod["vod_content"] = str(d.get("intro") or d.get("content") or "")
                videolist = d.get("videolist") if isinstance(d.get("videolist"), dict) else {}
                names, urls = [], []
                for line, eps in videolist.items():
                    parts = []
                    for ep in (eps if isinstance(eps, list) else []):
                        if not isinstance(ep, dict):
                            continue
                        value = str(ep.get("url") or "")
                        title = str(ep.get("name") or ep.get("title") or "")
                        if not value:
                            continue
                        if "url=" in value:
                            idx = value.index("url=") + 4
                            head, tail = value[:idx].strip(), value[idx:].strip()
                            self._record_parse(line, head)
                            value = tail
                        parts.append("%s$%s" % (title, value))
                    if parts:
                        names.append(line)
                        urls.append("#".join(parts))
                vod["vod_play_from"] = "$$$".join(names)
                vod["vod_play_url"] = "$$$".join(urls)
            else:
                info = d.get("vod_info") if isinstance(d.get("vod_info"), dict) else {}
                self._fill_common(vod, info, str(vid))
                self._episodes(vod, info, str(vid))
            result.append(vod)
        return {"list": result}

    # ================= 入口：播放 =================
    def _try_parse(self, candidates, vid):
        fallback = ""
        for api in candidates:
            if not api or api == "null":
                continue
            try:
                text = self._get(api + vid)
            except Exception:
                continue
            try:
                data = json.loads(text)
            except Exception:
                data = None
            if isinstance(data, dict) and "url" in data:
                if "header" in data:
                    header = data["header"]
                    if not isinstance(header, str):
                        header = json.dumps(header, ensure_ascii=False)
                    return {"parse": 1, "playUrl": header, "url": vid}
                continue
            if "<html" in text and any(re.search(p, text) for p in PARSE_PATTERNS):
                if not fallback:
                    fallback = api
        if fallback:
            return {"parse": 1, "playUrl": fallback, "url": vid}
        return None

    def playerContent(self, flag, id, vipFlags):
        candidates = self.parse_map.get(str(flag or "")) or []
        if candidates:
            hit = self._try_parse(candidates, str(id or ""))
            if hit:
                return hit
        raw = str(id or "")
        if is_video_format(raw):
            return {"parse": 0, "playUrl": "", "url": raw}
        return {"parse": 1, "jx": "1", "url": raw}
