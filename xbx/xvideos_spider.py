"""TVBox 站点源 — XVideos (https://www.xvideos.com/) — CatVodSpider Python 爬虫。

站点结构（2026-12-17 由用户浏览器 view-source 的首页/分类/搜索/详情 5 页确认；主机端对 xvideos.com 被阻断）：
  - 服务端渲染 HTML（桌面版 xv-responsive，中文文案）；
  - 首页 "/" 最新，分页 /new/{pg-1}（第 2 页 /new/1，末页 /new/1000 → 1001 页）；另有 /best；
  - 分类 /c/{Name}-{id}/ ，分页 /c/{Name}-{id}/{pg-1}；
  - 搜索 /?k={kw} ，分页 /?k={kw}&p={pg-1}；
  - 列表条目 div.thumb-block（id=video_{eid}）：a@href=/video.{eid}/{slug}、p.title a@title、
    img@data-src、span.duration（如 15分钟）；
  - 总页数：div.pagination 里 a.last-page 的文本（分类 297、首页 1001、搜索 85）；
  - 详情 /video.{eid}/{slug}：h2.page-title、meta[og:image]、ld+json VideoObject（duration/uploadDate/contentUrl）、
    li.main-uploader、a.is-keyword(/tags/)、a[href^=/c/]；
  - 播放地址在页面 JS 变量：html5player.setVideoUrlHigh / setVideoUrlLow / setVideoHLS，
    URL 内含 secure 过期时间戳 → playerContent 每次现抓详情页取新鲜地址。
"""
import json
import re
from html import unescape
from urllib.parse import quote, urljoin

from base.spider import Spider as BaseSpider

TIMEOUT = 15000


class Spider(BaseSpider):
    # ============ 初始化 ============
    def init(self, extend=""):
        opt = json.loads(extend) if extend else {}
        site = str(opt.get("site_url") or "https://www.xvideos.com/")
        self.site = site.rstrip("/")
        parts = self.site.split("/")
        if len(parts) >= 4:
            self.site = "/".join(parts[:3])
        self.ua = str(self.net.getUserAgent() or "") or \
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"

    # ============ 请求 ============
    def _get(self, path):
        url = path if path.startswith("http") else self.site + path
        opts = {
            "timeout": TIMEOUT,
            "headers": {
                "User-Agent": self.ua,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            },
        }
        resp = self.net.req(url, opts)
        if resp.get("error"):
            raise RuntimeError("请求失败: %s" % resp["error"])
        code = resp.get("code") or 0
        content = resp.get("content") or ""
        if not isinstance(content, str):
            content = content.decode("utf-8", "replace") if isinstance(content, (bytes, bytearray)) else str(content)
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        return content

    def _abs(self, url):
        url = str(url or "")
        if re.match(r"^https?://", url):
            return url
        return self.site + (url if url.startswith("/") else "/" + url)

    @staticmethod
    def _clean(text):
        return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", str(text or "")))).strip()

    # ============ 列表解析 ============
    def _parse_list(self, html):
        items, seen = [], set()
        for chunk in re.split(r'<div\s+id="video_', html)[1:]:
            a = re.search(r'<a\b[^>]*href="(/video\.[^"]+)"', chunk)
            if not a:
                continue          # profile 卡 / 广告
            href = unescape(a.group(1))
            vid = self._abs(href)
            if vid in seen:
                continue
            seen.add(vid)
            t = re.search(r'<p class="title">\s*<a\b[^>]*title="([^"]*)"', chunk)
            if not t:
                t = re.search(r'<p class="title">\s*<a\b[^>]*>(.*?)</a>', chunk, re.S)
            name = ""
            if t:
                name = self._clean(re.sub(r'<span class="duration">.*?</span>', "", t.group(1)) if "<" in t.group(1) else t.group(1))
            pic = re.search(r'data-src="([^"]+)"', chunk)
            dur = re.search(r'<span class="duration">([^<]*)</span>', chunk)
            items.append({
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": self._abs(pic.group(1)) if pic else "",
                "vod_remarks": self._clean(dur.group(1)) if dur else "",
            })
        return items

    def _pagecount(self, html):
        m = re.search(r'class="last-page"[^>]*>\s*(\d+)\s*<', html)
        if m:
            return int(m.group(1))
        nums = [int(x) for x in re.findall(r'class="no-page"[^>]*>\s*(\d+)\s*<', html)]
        return max(nums) if nums else 0

    # ============ 分类 ============
    def _categories(self):
        html = self._get("/")
        cats, seen = [], set()
        m = re.search(r'id="main-cats-sub-list"(.*?)</ul>', html, re.S)
        scope = m.group(1) if m else html
        for a in re.finditer(r'<a\b[^>]*href="(/c/[^"?#]+)"[^>]*>(.*?)</a>', scope, re.S):
            href, name = unescape(a.group(1)), self._clean(a.group(2))
            if not name or href in seen:
                continue
            seen.add(href)
            cats.append({"type_id": href, "type_name": name})
        return cats

    def homeContent(self, filter):
        classes = [
            {"type_id": "new", "type_name": "最新"},
            {"type_id": "best", "type_name": "最佳影片"},
        ]
        try:
            classes.extend(self._categories())
        except Exception:
            pass
        return {"class": classes}

    # ============ 首页推荐 ============
    def homeVideoContent(self):
        return {"list": self._parse_list(self._get("/"))}

    # ============ 分类列表 ============
    def categoryContent(self, tid, pg, filter, extend):
        n = max(1, int(str(pg or 1)))
        tid = str(tid or "new")
        if tid == "new":
            path = "/" if n <= 1 else "/new/%d" % (n - 1)
        elif tid == "best":
            path = "/best" if n <= 1 else "/best/%d" % (n - 1)
        else:
            base = tid if tid.startswith("/") else "/" + tid
            path = base if n <= 1 else "%s/%d" % (base.rstrip("/"), n - 1)
        html = self._get(path)
        items = self._parse_list(html)
        pagecount = self._pagecount(html)
        if pagecount and n > pagecount:
            items = []
        return {"list": items, "page": n, "pagecount": int(pagecount or 1), "limit": len(items)}

    # ============ 搜索 ============
    def searchContent(self, key, quick, pg):
        kw = self._clean(key)
        if not kw:
            return {"list": [], "page": 1, "pagecount": 1, "limit": 0}
        n = max(1, int(str(pg or 1)))
        if n <= 1:
            path = "/?k=" + quote(kw, safe="")
        else:
            path = "/?k=%s&p=%d" % (quote(kw, safe=""), n - 1)
        html = self._get(path)
        items = self._parse_list(html)
        pagecount = self._pagecount(html)
        if pagecount and n > pagecount:
            items = []
        return {"list": items, "page": n, "pagecount": int(pagecount or 1), "limit": len(items)}

    # ============ 详情解析 ============
    @staticmethod
    def _ld(html):
        m = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
        if not m:
            return {}
        try:
            return json.loads(unescape(m.group(1)))
        except Exception:
            return {}

    @staticmethod
    def _iso_duration(s):
        m = re.match(r"P(?:T)?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", str(s or ""))
        if not m or not any(m.groups()):
            return ""
        h, mi, se = (int(x or 0) for x in m.groups())
        return ("%d:%02d:%02d" % (h, mi, se)) if h else ("%d:%02d" % (mi, se))

    def _play_urls(self, html):
        def var(name):
            m = re.search(r"html5player\.%s\(\s*'([^']+)'\s*\)" % name, html) or \
                re.search(r'html5player\.%s\(\s*"([^"]+)"\s*\)' % name, html)
            return unescape(m.group(1).replace("\\/", "/")) if m else ""
        return {
            "high": var("setVideoUrlHigh"),
            "low": var("setVideoUrlLow"),
            "hls": var("setVideoHLS"),
        }

    def _detail_vod(self, vid, html):
        name = ""
        m = re.search(r'<h2[^>]*class="[^"]*page-title[^"]*"[^>]*>(.*?)</h2>', html, re.S)
        if m:
            raw = re.sub(r'<span[^>]*class="[^"]*(?:duration|video-hd-mark)[^"]*"[^>]*>.*?</span>', " ", m.group(1), flags=re.S)
            name = self._clean(raw)
        ld = self._ld(html)
        if not name:
            name = self._clean(ld.get("name", ""))

        pic = ""
        m = re.search(r'property="og:image"\s+content="([^"]+)"', html)
        if m:
            pic = self._abs(m.group(1))
        if not pic:
            th = ld.get("thumbnailUrl")
            if isinstance(th, list) and th:
                pic = self._abs(th[0])
            elif isinstance(th, str) and th:
                pic = self._abs(th)

        content = self._clean(ld.get("description", ""))
        tags = []
        for a in re.finditer(r'<a\b[^>]*href="/tags/[^"]+"[^>]*>(.*?)</a>', html, re.S):
            t = self._clean(a.group(1))
            if t and t not in tags:
                tags.append(t)
        if tags:
            content = (content + "\n标签：" + "、".join(tags)).strip()

        actors = ""
        m = re.search(r'<li class="main-uploader">.*?<span class="name">(.*?)</span>\s*<span class="user-subscribe"', html, re.S)
        if not m:
            m = re.search(r'<li class="main-uploader">.*?<span class="name">(.*?)</span>', html, re.S)
        if m:
            actors = self._clean(m.group(1))

        # 详情页没有「该视频所属分类」，/c/ 链接都是整站导航，不用作 type_name
        cats = []

        year = ""
        m = re.match(r"(\d{4})", str(ld.get("uploadDate") or ""))
        if m:
            year = m.group(1)

        remarks = self._iso_duration(ld.get("duration", ""))
        if not remarks:
            m = re.search(r'property="og:duration"\s+content="(\d+)"', html)
            if m:
                sec = int(m.group(1))
                remarks = "%d:%02d" % (sec // 60, sec % 60)

        urls = self._play_urls(html)
        has_play = bool(urls["high"] or urls["low"] or urls["hls"])
        page_url = self._abs(vid)   # 播放值用详情页地址，playerContent 现抓取新鲜地址
        froms, lines = [], []
        if has_play:
            if urls["high"] or urls["low"]:
                froms.append("mp4")
                lines.append("正片$" + page_url)
            if urls["hls"]:
                froms.append("HLS")
                lines.append("正片$" + page_url)

        return {
            "vod_id": vid,
            "vod_name": name,
            "vod_pic": pic,
            "vod_remarks": remarks,
            "vod_year": year,
            "vod_area": "",
            "vod_actor": actors,
            "vod_director": "",
            "vod_content": content,
            "type_name": ", ".join(cats),
            "vod_play_from": "$$$".join(froms),
            "vod_play_url": "$$$".join(lines),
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

    # ============ 播放 ============
    MEDIA_RE = re.compile(r"\.(m3u8|mp4|flv|mkv|mpd)(?:[/?#]|$)", re.I)

    def playerContent(self, flag, id, vipFlags):
        val = self._abs(id)
        header = {"User-Agent": self.ua, "Referer": self.site + "/"}
        if self.MEDIA_RE.search(val.split("#")[0]):
            return {"parse": 0, "url": val, "header": header}
        # 播放值是详情页地址：现抓一次取新鲜地址
        html = self._get(val)
        urls = self._play_urls(html)
        want_hls = "hls" in str(flag or "").lower()
        if want_hls:
            url = urls["hls"] or urls["high"] or urls["low"]
        else:
            url = urls["high"] or urls["low"] or urls["hls"]
        if not url:
            ld = self._ld(html)
            url = str(ld.get("contentUrl") or "")
        if not url:
            return {"parse": 0, "msg": "未找到播放地址"}
        return {"parse": 0, "url": self._abs(url), "header": header}
