"""TVBox 站点源 — AsianViralHub (https://asianviralhub.com/) — CatVodSpider Python 爬虫。

站点结构（2026-12-17 主机实测）：
  - KVS 内核 PHP 站点（nginx + PHP 8.1），服务端渲染 HTML，UTF-8；
  - 固定列表区：/latest-updates/{pg}/、/most-popular/{pg}/、/top-rated/{pg}/（每页 25 条）；
  - 分类：/categories/{slug}/ ，分页 /categories/{slug}/{pg}/；/categories/ 单页列出全部 255 个分类；
  - 排序：GET ?sort_by=post_date|video_viewed|rating|duration|most_commented|most_favourited（与分页可叠加）；
  - 搜索：/search/{kw}/ ，单页返回（无分页）；
  - 详情页：/video/{id}/{slug}/ ，内联脚本里有 video_url（带 v-acctoken 的 mp4 直链，短时效）；
    元数据在 JSON-LD（VideoObject）里；播放需 Referer，Range 实测 206 video/mp4。
"""
import json
import re
from html import unescape
from urllib.parse import quote, urljoin

from base.spider import Spider as BaseSpider

TIMEOUT = 15000

# 固定列表区（tid 前缀 s|）与分类（前缀 c|）
SECTIONS = [
    ("latest-updates", "最新更新"),
    ("most-popular", "最多观看"),
    ("top-rated", "最高评分"),
]
SORTS = [
    ("post_date", "最新"),
    ("video_viewed", "最多观看"),
    ("rating", "最高评分"),
    ("duration", "最长"),
    ("most_commented", "最多评论"),
    ("most_favourited", "最多收藏"),
]


class Spider(BaseSpider):
    # ============ 站点配置 ============
    LIST_PER_PAGE = 25

    # ============ 初始化 ============
    def init(self, extend=""):
        opt = json.loads(extend) if extend else {}
        self.site = str(opt.get("site_url") or "").rstrip("/")
        if not self.site:
            raise ValueError("ext.site_url 必填")
        self.ua = str(self.net.getUserAgent() or "") or \
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        self._cats = None

    # ============ 通用胶水 ============
    def _get(self, url):
        opts = {
            "timeout": TIMEOUT,
            "headers": {
                "User-Agent": self.ua,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            },
        }
        resp = self.net.req(url, opts)
        if resp.get("error"):
            raise RuntimeError(f"请求失败: {resp['error']}")
        code = resp.get("code") or 0
        if code >= 400:
            raise RuntimeError(f"HTTP {code}: {url}")
        content = resp.get("content") or ""
        if not isinstance(content, str):
            content = content.decode("utf-8", "replace") if isinstance(content, (bytes, bytearray)) else str(content)
        return content

    def _abs(self, url):
        url = str(url or "")
        if re.match(r"^https?://", url):
            return url
        return urljoin(self.site + "/", url)

    @staticmethod
    def _clean(text):
        return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", str(text or "")))).strip()

    @staticmethod
    def _play_line(episodes):
        parts = []
        for name, value in episodes:
            name = re.sub(r"[$#]", "", str(name)).strip()
            parts.append(f"{name or '正片'}${value}")
        return "#".join(parts)

    # ============ 解析：列表 ============
    VIDEO_HREF = re.compile(r"/video/(\d+)/")

    def _parse_list(self, html):
        items, seen = [], set()
        for chunk in html.split('<div class="th item">')[1:]:
            a = re.search(r'<a\b[^>]*class="media"[^>]*href="([^"]+)"', chunk)
            if not a or not self.VIDEO_HREF.search(a.group(1)):
                continue
            vid = self._abs(a.group(1))
            if vid in seen:
                continue
            seen.add(vid)
            t = re.search(r'<a\b[^>]*class="media"[^>]*href="[^"]*"[^>]*title="([^"]*)"', chunk)
            name = self._clean(t.group(1)) if t else ""
            if not name:
                t = re.search(r'<a\b[^>]*class="title"[^>]*>(.*?)</a>', chunk, re.S)
                name = self._clean(t.group(1)) if t else ""
            pic = re.search(r'<img\b[^>]*class="img"[^>]*src="([^"]+)"', chunk)
            boxes = re.findall(r'<div class="box[^"]*">\s*<span>([^<]*)</span>', chunk)
            dur = self._clean(boxes[0]) if boxes else ""
            items.append({
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": self._abs(pic.group(1)) if pic else "",
                "vod_remarks": dur,
            })
        return items

    def _pagecount(self, html):
        m = re.search(r'class="pagination-list"[^>]*>(.*?)</ul>', html, re.S)
        if not m:
            return 0
        nums = [int(x) for x in re.findall(r"<span>\s*(\d+)\s*</span>", m.group(1))]
        nums += [int(x) for x in re.findall(r'href="[^"]*/(\d+)/"', m.group(1))]
        return max(nums) if nums else 0

    # ============ 分类 ============
    def _load_cats(self):
        if self._cats is not None:
            return self._cats
        html = self._get(self.site + "/categories/")
        cats, seen = [], set()
        for b in re.findall(r'<div class="card-categories">.*?</div>\s*</div>\s*</div>', html, re.S):
            m = re.search(r'href="[^"]*/categories/([^"/]+)/"[^>]*title="([^"]*)"', b)
            if not m or m.group(1) in seen:
                continue
            slug, name = m.group(1), self._clean(m.group(2)) or m.group(1)
            if re.search(r"/tags/", b[:400]) and "categories" not in b[:400]:
                continue
            seen.add(slug)
            cats.append({"type_id": "c|" + slug, "type_name": name})
        if not cats:
            raise RuntimeError("未能从 /categories/ 解析到分类，站点结构可能已变化")
        self._cats = cats
        return cats

    # ============ 入口 1：分类与筛选 ============
    def homeContent(self, filter):
        classes = [{"type_id": "s|" + sid, "type_name": name} for sid, name in SECTIONS]
        classes.extend(self._load_cats())
        sort_filter = {
            "key": "sort",
            "name": "排序",
            "init": "post_date",
            "value": [{"n": n, "v": v} for v, n in SORTS],
        }
        filters = {c["type_id"]: [sort_filter] for c in classes}
        return {"class": classes, "filters": filters}

    # ============ 入口 2：首页推荐 ============
    def homeVideoContent(self):
        return {"list": self._parse_list(self._get(self.site + "/latest-updates/"))}

    # ============ 入口 3：分类列表 ============
    def _list_url(self, tid, pg, sort):
        tid = str(tid or "s|latest-updates")
        kind, _, slug = tid.partition("|")
        if kind == "c" and slug:
            base = f"{self.site}/categories/{quote(slug, safe='')}/"
        else:
            base = f"{self.site}/{quote(slug or 'latest-updates', safe='')}/"
        url = base if pg <= 1 else f"{base}{pg}/"
        if sort and sort != "post_date":
            url += "?sort_by=" + quote(str(sort), safe="")
        return url

    def categoryContent(self, tid, pg, filter, extend):
        n = max(1, int(str(pg or 1)))
        sort = ""
        if isinstance(extend, dict):
            sort = str(extend.get("sort") or "")
        url = self._list_url(tid, n, sort)
        html = self._get(url)
        items = self._parse_list(html)
        pagecount = self._pagecount(html)
        return {"list": items, "page": n, "pagecount": int(pagecount or 1),
                "limit": len(items) or self.LIST_PER_PAGE}

    # ============ 入口 4：搜索 ============
    def searchContent(self, key, quick, pg):
        kw = self._clean(key)
        if not kw:
            return {"list": [], "page": 1, "pagecount": 1, "limit": 0}
        n = max(1, int(str(pg or 1)))
        if n > 1:
            # 站点搜索结果单页返回，/search/{kw}/2/ 为 404
            return {"list": [], "page": n, "pagecount": 1, "limit": 0}
        html = self._get(f"{self.site}/search/{quote(kw, safe='')}/")
        items = self._parse_list(html)
        return {"list": items, "page": 1, "pagecount": 1, "limit": len(items)}

    # ============ 解析：详情页 ============
    @staticmethod
    def _ldjson(html):
        for m in re.finditer(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', html, re.S):
            raw = m.group(1).strip()
            if "VideoObject" not in raw:
                continue
            try:
                return json.loads(raw)
            except Exception:
                pass
        return {}

    @staticmethod
    def _iso8601_to_hms(s):
        m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", str(s or ""))
        if not m or not any(m.groups()):
            return ""
        h, mi, se = (int(x or 0) for x in m.groups())
        if h:
            return f"{h}:{mi:02d}:{se:02d}"
        return f"{mi}:{se:02d}"

    def _video_url(self, html):
        m = re.search(r"video_url:\s*'((?:[^'\\]|\\.)*)'", html)
        if not m:
            m = re.search(r'video_url:\s*"((?:[^"\\]|\\.)*)"', html)
        if not m:
            m = re.search(r"video_alt_url:\s*'((?:[^'\\]|\\.)*)'", html)
        return unescape(m.group(1).replace("\\/", "/")) if m else ""

    def _detail_vod(self, vid, html):
        ld = self._ldjson(html)

        name = ""
        m = re.search(r'<h1[^>]*class="[^"]*info-title[^"]*"[^>]*>(.*?)</h1>', html, re.S)
        if m:
            name = self._clean(m.group(1))
        if not name:
            name = self._clean(ld.get("name", ""))

        pic = self._abs(ld.get("thumbnailUrl", "")) if ld.get("thumbnailUrl") else ""
        if not pic:
            m = re.search(r'<img\b[^>]*class="[^"]*player-poster[^"]*"[^>]*src="([^"]+)"', html)
            pic = self._abs(m.group(1)) if m else ""

        content = self._clean(ld.get("description", ""))
        if not content:
            m = re.search(r'<div class="info-text">(.*?)</div>', html, re.S)
            content = self._clean(m.group(1)) if m else ""

        year = ""
        m = re.match(r"(\d{4})", str(ld.get("uploadDate") or ""))
        if m:
            year = m.group(1)

        # 分类 / 标签 / 演员
        cats, tags = [], []
        for m in re.finditer(r'<div class="title">\s*([^<:]+?)\s*:\s*</div>\s*<div class="list">(.*?)</div>', html, re.S):
            label = m.group(1).strip().lower()
            names = [self._clean(x) for x in re.findall(r'<a\b[^>]*>(.*?)</a>', m.group(2), re.S)]
            names = [x for x in names if x]
            if label.startswith("categor"):
                cats = names
            elif label.startswith("tag"):
                tags = names
        if not cats and isinstance(ld.get("genre"), list):
            cats = [str(x) for x in ld.get("genre") if x]

        actors = []
        for a in re.finditer(r'<a\b[^>]*class="model"[^>]*>(.*?)</a>', html, re.S):
            n = self._clean(a.group(1))
            if n and n not in actors:
                actors.append(n)
        if not actors and isinstance(ld.get("actor"), list):
            actors = [a.get("name", "") for a in ld["actor"] if isinstance(a, dict) and a.get("name")]

        views = ""
        m = re.search(r'"userInteractionCount":\s*"?(\d+)"?', html)
        if m:
            views = m.group(1)
        else:
            m = re.search(r'<span>([\d.,KMkm]+)\s*views</span>', html)
            if m:
                views = m.group(1)

        duration = self._iso8601_to_hms(ld.get("duration", ""))
        has_play = bool(self._video_url(html))   # 仅校验有源；播放值用页面地址，避免保存短时效签名直链

        return {
            "vod_id": vid,
            "vod_name": name,
            "vod_pic": pic,
            "vod_remarks": duration or views,
            "vod_year": year,
            "vod_area": "",
            "vod_actor": ", ".join(actors),
            "vod_director": "",
            "vod_content": content,
            "type_name": ", ".join(cats),
            "vod_play_from": "默认" if has_play else "",
            "vod_play_url": self._play_line([("正片", self._abs(vid))]) if has_play else "",
        }

    def detailContent(self, ids):
        result = []
        for vid in ids:
            url = self._abs(vid)
            html = self._get(url)
            vod = self._detail_vod(vid, html)
            if not vod.get("vod_play_url"):
                vod["vod_remarks"] = "无播放源"
            result.append(vod)
        return {"list": result}

    # ============ 入口 5：播放 ============
    MEDIA_RE = re.compile(r"\.(m3u8|mp4|flv|mkv|mpd)(?:[/?#]|$)", re.I)

    def playerContent(self, flag, id, vipFlags):
        url = self._abs(id)
        header = {"User-Agent": self.ua, "Referer": self.site + "/"}
        if "/get_file/" in url or self.MEDIA_RE.search(url.split("#")[0]):
            return {"parse": 0, "url": url, "header": header}
        # 播放值 = 视频详情页（或 embed 页）：现抓一次，取新鲜 v-acctoken 直链
        html = self._get(url)
        play = self._video_url(html)
        if not play:
            return {"parse": 0, "msg": "未找到播放地址（可能需要登录或视频已失效）"}
        return {"parse": 0, "url": self._abs(play), "header": header}
