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


# ================= AppYs 常量（全部由 JZU.d 解出） =================
RE_API_VOD_SLASH = r"api\.php/.*?/vod"     # f19
RE_API_VOD_DOT = r"api\.php/.+?\.vod"      # f20
RE_QUERY = r"/.+\?.+="                     # f21
RE_URL_PARAM = r".*(url|v|vid|php\?id)="   # f22
RE_HOST = r"https?://[^/]*"                # f23

# f24：解析接口特征（命中说明该线路是第三方解析站）
PARSE_API_PATTERNS = [
    r"jx\.+huimaojia\.+com/player", r"py\.+789pan\.+cn/player/tm\.php\?url=",
    r"ztys\.+waruanzy\.+com/player/\?url=", r"yingshi\.+waruanzy\.+com/789pan/\?url=",
    r"vip\.+parwix\.+com:4433/player/\?url=", r"api\.+cxitco\.+cn", r"/vip\.+renrenmi\.cc",
    r"yanbing\.+parwix\.+com:4433/player", r"json\.+cantin\.+cc/apijson\.php",
    r"ffdm\.+miaoletv\.+com/\?url=", r"vip\.+sylwl\.+cn/api/\?key=", r"jx\.+dikotv\.+com/\?url=",
    r"zly\.+xjqxz\.+top/player/\?url=", r"5znn\.+xyz/m3u8\.+php", r"uid=1735&my=",
    r"api\.+xkvideo\.+design/m3u8\.+php\?url=", r"play\.+szbodankyy\.+com/xxoocnmb",
    r"vip\.+fj6080\.+xyz/player/\?url=", r"a\.+dxzj88\.+com/jiexi", r"host\.+q-q\.+wang/api",
    "保佑",
]
# f25：播放页特征（交 App 嗅探时用）
PLAY_PAGE_PATTERNS = [
    r"player=new", r'<div id="video"', r'<div id="[^"]*?player"', r"//视频链接",
    r"HlsJsPlayer\(", r'<iframe[\s\S]*?src="[^"]+?"', r'<video[\s\S]*?src="[^"]+?"',
]

WD_SITES = ["esellauto", "1.14.63.101", "zjys", "dcd", "lxue", "weetai.cn", "haokanju1",
            "fit:8", "zjj.life", "love9989", "8d8q", "lk.pxun", "hgyx", "521x5", "lxyyy",
            "0818tv", "diyoui", "diliktv", "ppzhu", "aitesucai", "zz.ci", "chxjon",
            "watchmi", "vipbp", "bhtv", "xfykl"]

# m31：平台英文标识 → 线路中文名
LINE_ALIAS = {"youku": "优酷M", "qq": "腾讯M", "iqiyi": "爱奇艺M", "qiyi": "奇艺M",
              "letv": "乐视M", "sohu": "搜狐M", "tudou": "土豆M", "pptv": "PPTVM",
              "mgtv": "芒果TVM", "wasu": "华数M", "bilibili": "哔哩M"}

# m27：各种播放地址 → 对应解析入口（百度跳转包装）
BAIDU = "https://www.baidu.com/s?wd="
PARSE_TEMPLATES = {
    "RongXingVR": BAIDU + "https://fast.rongxingvr.cn:8866/api/?key=nShWumGdMIbTwngTbI&url=",
    "LT": BAIDU + "http://jiexi.yunl.cc/api/?key=xYNESYSvHp1DV2ckKs&url=",
    "renrenmi": BAIDU + "https://kuba.renrenmi.cc:2266/api/?key=Y6UYLYtjImTCKe98JD&url=",
    ".html": BAIDU + "http://1.117.152.239:39000/?url=",
    "xfy": BAIDU + "https://play.tkys.tv/?url=",
    "www.bilibili.com": BAIDU + "https://jx.parwix.com:4433/player/?url=",
    "cztv": BAIDU + "https://json.hfyrw.com/mao.go?url=",
    "lktv": BAIDU + "https://play.tkys.tv/?url=",
}
DEFAULT_PARSE = BAIDU + "http://cache.dmtt.xyz/xfyjx/xfyjx.php?url="

MEDIA_RE = re.compile(r"\.(m3u8|mp4|flv|mkv|avi|ts|mov|wmv)(\?|$)", re.I)


def is_video_format(url):
    return bool(MEDIA_RE.search(str(url or ""))) or ("m3u8" in str(url)) or ("mp4" in str(url))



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
    """AppYs — 苹果CMS「appys」API 采集 + 第三方解析接口适配（官方资源站）。

    来源：jar/XYQ.jar → com.github.catvod.spider.AppYs（反编译完整，77 KB）。
    ext 就是 API 根（Java: init → f26 = str）。

    与 AppYsV2 同属 appys 家族，URL 拼装规则一致（m28/m32/m33/m34/m36/m37），
    差别在于 AppYs 多了一整套「播放地址 → 解析接口」的适配逻辑：
      - m26：按线路选解析接口（f27 缓存详情阶段记下的线路→解析接口映射）；
      - m27：按地址特征挑解析入口——.m3u8/.mp4//obj/tos 直链走默认解析，
        RongXingVR / LT / renrenmi / .html / xfy / bilibili / cztv / lktv 各有专用入口，
        其余按站点标记（zhenfy、cztv、1.14.63.101、fit:8、diliktv.xyz、ppzhu.vip、
        api.8d8q.com、haokanju1.cc …）决定要不要拼 &app=10000&account=…&password=… 参数；
      - m24：播放结果组装——baidu.com 包装的地址拆出真实地址再解；
        duoduozy.com / suoyo.cc 走 6080kan app.php 并带固定 header；
        xfy 直接解 JSON；api.iopenyun.com:88 带 ua/header；cat.wkfile.com 带 Lavf UA；
        直链 .m3u8/.mp4 且带 bilibili.com / mgtv.com 时分别补 Referer；
        其它含 <html 的交 App 嗅探（parse=1）。
      - m31：youku/qq/iqiyi/… 等平台标识映射成「优酷M/腾讯M/…」线路名。
    """

    UA_DART214 = "Dart/2.14 (dart:io)"
    UA_DART215 = "Dart/2.15 (dart:io)"
    UA_OKHTTP = "okhttp/4.1.0"
    UA_DALVIK = "Dalvik/2.1.0"
    SKIP_CLASS = ("伦理", "情色", "福利")
    XFY_SUFFIX = "&app=10000&account=272775028&password=qq272775028"

    def __init__(self):
        self.net = None
        self.api = ""
        self.line_parse = {}     # f27：线路名 → 解析接口

    def init(self, extend=""):
        self.api = str(extend or "").strip()
        self.line_parse = {}

    # ================= UA / 请求 =================
    def _ua(self, url):
        url = str(url or "")
        if "api.php/app" in url or "xgapp" in url or "freekan" in url:
            return self.UA_DART214
        if any(k in url for k in ("zsb", "fkxs", "xays", "xcys", "szys", "dxys", "ytys", "qnys")):
            return self.UA_DART215
        if ".vod" in url:
            return self.UA_OKHTTP
        return self.UA_DALVIK

    def _get(self, url, headers=None):
        h = dict(headers or {"User-Agent": self._ua(url)})
        resp = self.net.req(url, {"timeout": TIMEOUT, "headers": h})
        if resp.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (resp["error"], url))
        if (resp.get("code") or 0) >= 400:
            raise RuntimeError("HTTP %s: %s" % (resp.get("code"), url))
        return resp.get("content") or ""

    def _get_json(self, url, headers=None):
        try:
            return json.loads(self._get(url, headers))
        except Exception:
            raise RuntimeError("JSON 解析失败: %s" % url)

    # ================= URL 拼装（m28/m32/m33/m34/m36/m37） =================
    def _search_url(self, api, wd):
        if ".vod" in api:
            return (api + "/list?wd=" + wd + "&page=") if "iopenyun.com" in api else (api + "?wd=" + wd + "&page=")
        if "api.php/app" in api or "xgapp" in api:
            return api + "search?text=" + wd + "&pg="
        if re.search(RE_API_VOD_SLASH, api):
            return (api + "?ac=list&wd=" + wd + "&page=") if any(k in api for k in WD_SITES) \
                else (api + "?ac=list&zm=" + wd + "&page=")
        return ""

    def _cat_prefix(self, api):
        if "api.php/app" in api or "xgapp" in api:
            return ("http://www.dijiaxia.com/api.php/app/" + "video?tid=") if "dijiaxia" in api \
                else (api + "video?tid=")
        if ".vod" not in api:
            return api + "?ac=list&class="
        return (api + "/list?type=") if "iopenyun.com" in api else (api + "?type=")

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
        return "" if ".vod" not in api else (api + "/vodPhbAll")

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
        return d if isinstance(d, list) else []

    @staticmethod
    def _join(values):
        return ",".join(str(v) for v in values if v is not None)

    @staticmethod
    def _line_name(raw):
        return LINE_ALIAS.get(str(raw or "").strip(), str(raw or "").strip())

    # ================= 入口：分类 =================
    def homeContent(self, filter):
        url = self._home_url(self.api)
        classes = []
        if not url:
            for part in "".split("\n")[0].split("+")[1:]:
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
        data = self._get_json(self._fill_category(self.api, tid, n, extend))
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
        url = self._rank_url(self.api)
        fallback = not url
        if fallback:
            url = self._cat_prefix(self.api) + "movie&page=1&area=&type=&start="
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
        url = self._search_url(self.api, quote(wd))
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
    def _record(self, line, parse_api):
        if not parse_api:
            return
        self.line_parse.setdefault(line, [])
        if parse_api not in self.line_parse[line]:
            self.line_parse[line].append(parse_api)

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

    def _episodes(self, vod, info):
        names, urls = [], []
        for ep in (info.get("vod_play_list") or []):
            if not isinstance(ep, dict):
                continue
            line = self._line_name(str(ep.get("name") or ep.get("code") or ""))
            url = str(ep.get("url") or "")
            if not url:
                continue
            names.append(line or ("第%d集" % (len(names) + 1)))
            urls.append(url)
            self._record(line, str(ep.get("parse_api") or "").strip())
        vod["vod_play_from"] = "$$$".join(names)
        vod["vod_play_url"] = "$$$".join(urls)

    def detailContent(self, ids):
        result = []
        for vid in ids:
            data = self._get_json(self._detail_prefix(self.api) + str(vid))
            vod = {"vod_id": str(vid), "vod_name": "", "vod_pic": "", "type_name": "",
                   "vod_year": "", "vod_area": "", "vod_remarks": "", "vod_actor": "",
                   "vod_director": "", "vod_content": "", "vod_play_from": "", "vod_play_url": ""}
            d = data.get("data") if isinstance(data.get("data"), dict) else {}
            if "api.php/app/" in self.api:
                self._fill_common(vod, d, str(vid))
                self._episodes(vod, d)
            elif ".vod" in self.api:
                self._fill_common(vod, d, str(vid))
                if not vod["vod_name"]:
                    vod["vod_name"] = str(d.get("title") or "")
                if not vod["vod_pic"]:
                    vod["vod_pic"] = str(d.get("img_url") or "")
                for key, field in (("type", "type_name"), ("area", "vod_area"),
                                   ("actor", "vod_actor"), ("director", "vod_director")):
                    if isinstance(d.get(key), list):
                        vod[field] = self._join(d[key])
                if not vod["vod_remarks"]:
                    vod["vod_remarks"] = str(d.get("trunk") or d.get("state") or "")
                if not vod["vod_content"]:
                    vod["vod_content"] = str(d.get("intro") or d.get("content") or "")
                videolist = d.get("videolist") if isinstance(d.get("videolist"), dict) else {}
                names, urls = [], []
                for line, eps in videolist.items():
                    line = self._line_name(line)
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
                            self._record(line, value[:idx].strip())
                            value = value[idx:].strip()
                        parts.append("%s$%s" % (title, value))
                    if parts:
                        names.append(line)
                        urls.append("#".join(parts))
                vod["vod_play_from"] = "$$$".join(names)
                vod["vod_play_url"] = "$$$".join(urls)
            else:
                info = d.get("vod_info") if isinstance(d.get("vod_info"), dict) else {}
                self._fill_common(vod, info, str(vid))
                self._episodes(vod, info)
            result.append(vod)
        return {"list": result}

    # ================= 入口：播放（m26/m27/m24） =================
    def _pick_parse(self, line, vid):
        """m26：按线路选解析接口。"""
        api = self.api
        if re.search(RE_API_VOD_DOT, api) or ("api.php/app/" in api) or ("xgapp" in api):
            return self.line_parse.get(line, [""])[0] if self.line_parse.get(line) else ""
        candidates = self.line_parse.get(line) or []
        for c in candidates:
            if c and any(re.search(p, c) for p in PARSE_API_PATTERNS):
                return c
        return ""

    def _build_url(self, line_parse, vid):
        """m27：按地址特征挑解析入口。"""
        api = self.api
        direct = (vid.endswith(".m3u8") or vid.endswith(".mp4") or "/obj/tos" in vid)
        if ("xgapp" in api) or ("api.php/app/" in api) or (".vod" in api):
            if direct:
                return (DEFAULT_PARSE + vid.split("url=")[1]) if "url=" in vid else (DEFAULT_PARSE + vid)
            if "RongXingVR" in vid and "url=" not in line_parse:
                return PARSE_TEMPLATES["RongXingVR"] + vid
            if "LT" in vid and "url=" not in line_parse:
                return PARSE_TEMPLATES["LT"] + vid
            if "renrenmi" in vid and "url=" not in line_parse:
                return PARSE_TEMPLATES["renrenmi"] + vid
            if ".html" in vid and "url=" not in line_parse:
                return PARSE_TEMPLATES[".html"] + vid
            if "xfy" in vid:
                return PARSE_TEMPLATES["xfy"] + vid
            return DEFAULT_PARSE + line_parse + vid
        if not re.search(RE_API_VOD_SLASH, api):
            return DEFAULT_PARSE + vid
        if direct:
            return (DEFAULT_PARSE + vid.split("url=")[1]) if "url=" in vid else (DEFAULT_PARSE + vid)
        if "xfy" in vid:
            return (PARSE_TEMPLATES["xfy"] + vid.split("url=")[1]) if "url=" in vid else (PARSE_TEMPLATES["xfy"] + vid)
        if "www.bilibili.com" in vid:
            return (PARSE_TEMPLATES["www.bilibili.com"] + vid.split("url=")[1]) if "url=" in vid \
                else (PARSE_TEMPLATES["www.bilibili.com"] + vid)
        special = ("zhenfy", "cztv", "1.14.63.101", "fit:8", "diliktv.xyz", "ppzhu.vip",
                   "api.8d8q.com", "haokanju1.cc")
        if not any(k in api for k in special):
            if any(k in api for k in ("lxyyy", "j.zjj.life", "lktv", "0818tv", "ruoxinew")):
                return (PARSE_TEMPLATES["lktv"] + vid.split("url=")[1]) if "url=" in vid \
                    else (PARSE_TEMPLATES["lktv"] + vid)
            return DEFAULT_PARSE + vid
        return DEFAULT_PARSE + vid + self.XFY_SUFFIX

    def playerContent(self, flag, id, vipFlags):
        raw = str(id or "")
        line_parse = self._pick_parse(str(flag or ""), raw)
        url = self._build_url(line_parse, raw)
        # m24：播放结果组装
        if "baidu.com" not in url:
            return {"parse": 1, "playUrl": "", "url": url}
        real = url.split("wd=", 1)[1] if "wd=" in url else url
        if "duoduozy.com" in real or "suoyo.cc" in real:
            try:
                data = self._get_json("https://www.6080kan.cc/app.php?url=" + real)
                return {"parse": 0, "playUrl": "", "url": str(data.get("url") or ""),
                        "header": '{"User-Agent":" Mozilla/5.0 (Windows NT 10.0; WOW64) AppleWebKit/537.36 '
                                  '(KHTML, like Gecko) Chrome/72.0.3626.81 Safari/537.36 SE 2.X MetaSr 1.0",'
                                  '"referer":" https://player.duoduozy.com","origin":" https://dp.duoduozy.com",'
                                  '"Host":" cache.m3u8.suoyo.cc"}'}
            except Exception:
                return {"parse": 1, "playUrl": "", "url": url}
        if "xfy" in real:
            try:
                data = self._get_json(real)
                return {"parse": 0, "playUrl": "", "url": str(data.get("url") or ""),
                        "header": '{"referer":" appguapi.lihaoyun.top:11543","User-Agent":" Dart/2.14 (dart:io)"}'}
            except Exception:
                return {"parse": 1, "playUrl": "", "url": url}
        if "api.iopenyun.com:88" in real:
            return {"parse": 1, "playUrl": "", "url": real,
                    "ua": "Mozilla/5.0 Windows10",
                    "header": '{"Referer":"https://user.iopenyun.com:520/user/video/"}'}
        if "cat.wkfile.com" in real:
            return {"parse": 1, "playUrl": "", "url": real,
                    "header": '{"User-Agent":" Lavf/58.12.100","Referer":" wkfile.com"}'}
        if real.endswith(".m3u8") or real.endswith(".mp4"):
            header = ""
            if "bilibili.com" in raw:
                header = '{"User-Agent":" Mozilla/5.0", "Referer":" "}'
            elif "www.mgtv.com" in raw:
                header = '{"User-Agent":" Lavf/58.12.100","Referer":" wkfile.com"}'
            return {"parse": 0, "playUrl": "", "url": real, **({"header": header} if header else {})}
        try:
            text = self._get(real)
        except Exception:
            return {"parse": 1, "playUrl": "", "url": url}
        if "<html" in text and any(re.search(p, text) for p in PLAY_PAGE_PATTERNS):
            return {"parse": 1, "playUrl": "", "url": url}
        try:
            data = json.loads(text)
            return {"parse": 0, "playUrl": "", "url": str(data.get("url") or real)}
        except Exception:
            return {"parse": 1, "playUrl": "", "url": url}
