"""TVBox 站点源 — EroGarga (https://www.erogarga.com/) — CatVodSpider Python 爬虫。

站点结构（2026-12-17 由用户浏览器存档的 HTML 侦察）：
  - WordPress 7.1.5 + retroTube 主题；
  - 首页 / 分页 /page/{pg}/ 为 Latest videos（每页 50 条）；
  - 分类 = WordPress 标签，URL /ero/{slug}/ ，分页 /ero/{slug}/page/{pg}/，
    标签清单来自页面侧栏标签云小工具 .wp-block-tag-cloud（首页无，分类页有）；
  - 搜索 GET /?s={kw}，单页返回全部结果，无分页；
  - 详情页内嵌 <video><source src="...mp4">，直链播放（托管域 pinkclk.click）。

注意：整站有 Cloudflare 托管挑战，非浏览器客户端可能收到 403 "Just a moment..."。
本爬虫遇到挑战页会抛出明确错误，不返回空列表。
"""
import json
import re
from html import unescape
from urllib.parse import quote, urljoin

from base.spider import Spider as BaseSpider

TIMEOUT = 15000


class Spider(BaseSpider):
    # ============ 站点配置 ============
    LATEST_URL = "/"
    LATEST_PAGED = "/page/{pg}/"
    TAG_URL = "/ero/{tid}/"
    TAG_PAGED = "/ero/{tid}/page/{pg}/"
    SEARCH_URL = "/?s={kw}"
    # 标签云所在页（首页没有该小工具；任一标签页都有）
    TAGCLOUD_SOURCE = "/ero/70s/"

    # ============ 初始化 ============
    def init(self, extend=""):
        opt = json.loads(extend) if extend else {}
        self.site = str(opt.get("site_url") or "").rstrip("/")
        if not self.site:
            raise ValueError("ext.site_url 必填")
        self.ua = str(self.net.getUserAgent() or "")

    # ============ 通用胶水 ============
    CHALLENGE_MARKS = ("Just a moment", "_cf_chl_opt", "challenge-platform", "cf-mitigated")

    def _get(self, url):
        opts = {
            "timeout": TIMEOUT,
            "headers": {
                "User-Agent": self.ua,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9,es;q=0.8",
            },
        }
        resp = self.net.req(url, opts)
        if resp.get("error"):
            raise RuntimeError(f"请求失败: {resp['error']}")
        code = resp.get("code") or 0
        content = resp.get("content") or ""
        if code == 429:
            raise RuntimeError("HTTP 429: " + url)
        if code >= 400:
            if isinstance(content, str) and any(k in content for k in self.CHALLENGE_MARKS):
                raise RuntimeError(
                    f"被 Cloudflare 人机验证拦截（HTTP {code}）：{url}。请在能通过验证的网络/设备上重试")
            raise RuntimeError(f"HTTP {code}: {url}")
        if not isinstance(content, str):
            content = content.decode("utf-8", "replace") if isinstance(content, (bytes, bytearray)) else str(content)
        if any(k in content for k in self.CHALLENGE_MARKS) and "loop-video" not in content:
            raise RuntimeError(f"返回的是 Cloudflare 验证页而不是站点内容: {url}")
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
    ARTICLE_RE = re.compile(r'<article\b[^>]*class="[^"]*loop-video[^"]*"[^>]*>.*?</article>', re.S)

    def _main_scope(self, html):
        m = re.search(r"<main\b[^>]*>(.*?)</main>", html, re.S)
        return m.group(1) if m else html

    def _parse_list(self, html):
        scope = self._main_scope(html)
        items, seen = [], set()
        for block in self.ARTICLE_RE.findall(scope):
            a = re.search(r'<a\b[^>]*href="([^"]+)"[^>]*>', block)
            if not a:
                continue
            vid = self._abs(a.group(1))
            if vid in seen:
                continue
            seen.add(vid)
            t = re.search(r'<a\b[^>]*title="([^"]*)"', block)
            name = self._clean(t.group(1)) if t else ""
            if not name:
                s = re.search(r'<header class="entry-header">\s*<span[^>]*>(.*?)</span>', block, re.S)
                name = self._clean(s.group(1)) if s else ""
            pic = re.search(r'<img\b[^>]*class="[^"]*video-main-thumb[^"]*"[^>]*src="([^"]+)"', block)
            if not pic:
                pic = re.search(r'<img\b[^>]*src="([^"]+)"', block)
            dur = re.search(r'<span class="duration">.*?</i>\s*([^<]+?)\s*</span>', block, re.S)
            items.append({
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": self._abs(pic.group(1)) if pic else "",
                "vod_remarks": self._clean(dur.group(1)) if dur else "",
            })
        return items

    def _pagecount(self, html):
        m = re.search(r'<div class="pagination">(.*?)</div>', html, re.S)
        if not m:
            return 0
        block = m.group(1)
        nums = [int(x) for x in re.findall(r"/page/(\d+)/", block)]
        if not nums:
            last = re.search(r'href="([^"]+)"[^>]*>\s*Last\s*<', block)
            if last:
                n = re.search(r"/page/(\d+)/", last.group(1))
                if n:
                    nums.append(int(n.group(1)))
        return max(nums) if nums else 0

    # ============ 分类（标签云） ============
    def _parse_tagcloud(self, html):
        out, seen = [], set()
        for m in re.finditer(r"<a\b[^>]*>", html):
            tag = m.group(0)
            if "tag-cloud-link" not in tag:
                continue
            href = re.search(r'href="([^"]+)"', tag)
            if not href:
                continue
            slug = re.search(r"/ero/([^/\"?#]+)", href.group(1))
            if not slug or slug.group(1) in seen:
                continue
            tail = html[m.end(): m.end() + 400]
            name = self._clean(tail.split("</a>")[0])
            if not name:
                continue
            seen.add(slug.group(1))
            out.append({"type_id": slug.group(1), "type_name": name})
        return out

    def _categories(self):
        html = self._get(self.site + self.TAGCLOUD_SOURCE)
        classes = [{"type_id": "latest", "type_name": "最新"}]
        classes.extend(self._parse_tagcloud(html))
        if len(classes) <= 1:
            raise RuntimeError("未能从标签云解析到分类，站点结构可能已变化")
        return classes

    # ============ 入口 1：分类 ============
    def homeContent(self, filter):
        return {"class": self._categories()}

    # ============ 入口 2：首页推荐 ============
    def homeVideoContent(self):
        return {"list": self._parse_list(self._get(self.site + "/"))}

    # ============ 入口 3：分类列表 ============
    def categoryContent(self, tid, pg, filter, extend):
        n = max(1, int(str(pg or 1)))
        tid = str(tid or "latest")
        if tid in ("latest", ""):
            url = self.site + "/" if n <= 1 else self.site + self.LATEST_PAGED.format(pg=n)
        else:
            slug = quote(tid, safe="")
            url = self.site + (self.TAG_URL if n <= 1 else self.TAG_PAGED).format(tid=slug, pg=n)
        html = self._get(url)
        items = self._parse_list(html)
        pagecount = self._pagecount(html)
        if n > 1 and not items and not pagecount:
            return {"list": [], "page": n, "pagecount": 0, "limit": 0}
        return {"list": items, "page": n, "pagecount": int(pagecount or 1), "limit": len(items)}

    # ============ 入口 4：搜索 ============
    def searchContent(self, key, quick, pg):
        kw = self._clean(key)
        if not kw:
            return {"list": [], "page": 1, "pagecount": 1, "limit": 0}
        n = max(1, int(str(pg or 1)))
        if n > 1:
            # 搜索结果无分页（站点单页返回全部）
            return {"list": [], "page": n, "pagecount": 1, "limit": 0}
        html = self._get(self.site + self.SEARCH_URL.format(kw=quote(kw, safe="")))
        items = self._parse_list(html)
        return {"list": items, "page": 1, "pagecount": 1, "limit": len(items)}

    # ============ 入口 5：详情 ============
    def _detail_vod(self, vid, html):
        name = ""
        m = re.search(r'<h1[^>]*class="[^"]*entry-title[^"]*"[^>]*>(.*?)</h1>', html, re.S)
        if m:
            name = self._clean(m.group(1))
        if not name:
            m = re.search(r'<meta\b[^>]*itemprop="name"[^>]*content="([^"]*)"', html)
            name = self._clean(m.group(1)) if m else ""

        pic = ""
        m = re.search(r'<video\b[^>]*poster="([^"]+)"', html)
        if m:
            pic = self._abs(m.group(1))
        if not pic:
            m = re.search(r'<meta\b[^>]*itemprop="thumbnailUrl"[^>]*content="([^"]*)"', html)
            pic = self._abs(m.group(1)) if m else ""

        # 简介区（含 Director / Studio / Starring / Description）
        desc_html, desc_text = "", ""
        m = re.search(r'<div class="desc[^"]*">(.*?)</div>', html, re.S)
        if m:
            desc_html = m.group(1)
            desc_text = self._clean(desc_html)

        director = ""
        m = re.search(r"Director\s*:\s*([^|]+?)(?:\s+(?:Studio|Starring|Description)\s*:|\s*$)", desc_text)
        if m:
            director = m.group(1).strip(" ,;")

        actor = ""
        m = re.search(r"Starring\s*:\s*(.+?)(?:\s+Description\s*:|\s*$)", desc_text)
        if m:
            actor = m.group(1).strip(" ,;")

        tags = []
        for tm in re.finditer(r'<div class="tags-list">(.*?)</div>', html, re.S):
            for a in re.finditer(r'<a\b[^>]*href="[^"]*/ero/([^/"]+)/?"[^>]*>(.*?)</a>', tm.group(1), re.S):
                t = self._clean(a.group(2))
                if t and t not in tags:
                    tags.append(t)

        year = ""
        ym = re.findall(r"\((\d{4})(?:\s*[-–]\s*\d{4})?\)", name)
        if ym:
            year = ym[-1]
        if not year:
            m = re.search(r'itemprop="uploadDate"[^>]*content="(\d{4})', html)
            year = m.group(1) if m else ""

        # 播放源：详情页 <video><source src> 或 meta contentUrl
        play_url = ""
        m = re.search(r'<video\b[^>]*>(.*?)</video>', html, re.S)
        if m:
            s = re.search(r'<source\b[^>]*src="([^"]+)"', m.group(1))
            if s:
                play_url = self._abs(s.group(1))
        if not play_url:
            m = re.search(r'<meta\b[^>]*itemprop="contentUrl"[^>]*content="([^"]+)"', html)
            if m and m.group(1).strip():
                play_url = self._abs(m.group(1))

        decade = {"60s", "70s", "80s", "90s", "2000s"}
        area = next((t for t in tags if t.lower() not in decade), "")

        vod = {
            "vod_id": vid,
            "vod_name": name,
            "vod_pic": pic,
            "vod_remarks": "无播放源" if not play_url else "",
            "vod_year": year,
            "vod_area": area,
            "vod_actor": actor,
            "vod_director": director,
            "vod_content": desc_text,
            "type_name": ", ".join(tags),
            "vod_play_from": "默认" if play_url else "",
            "vod_play_url": self._play_line([("正片", play_url)]) if play_url else "",
        }
        return vod

    def detailContent(self, ids):
        result = []
        for vid in ids:
            html = self._get(self._abs(vid))
            result.append(self._detail_vod(vid, html))
        return {"list": result}

    # ============ 入口 6：播放 ============
    MEDIA_RE = re.compile(r"\.(m3u8|mp4|flv|mkv|mpd)(\?|$)", re.I)

    def playerContent(self, flag, id, vipFlags):
        url = self._abs(id)
        if self.MEDIA_RE.search(url.split("#")[0]):
            return {
                "parse": 0,
                "url": url,
                "header": {
                    "User-Agent": self.ua,
                    "Referer": self.site + "/",
                },
            }
        # 播放值不是媒体直链：当作详情/播放页地址，取页面内嵌 <source>
        html = self._get(url)
        m = re.search(r'<source\b[^>]*src="([^"]+)"', html) or \
            re.search(r'<video\b[^>]*src="([^"]+)"', html)
        if not m:
            return {"parse": 0, "msg": "未找到播放地址"}
        return {
            "parse": 0,
            "url": self._abs(m.group(1)),
            "header": {"User-Agent": self.ua, "Referer": self.site + "/"},
        }
