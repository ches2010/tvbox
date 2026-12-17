"""Pornavhd TVBox 源（CatVodSpider Python）。

站点：http://pornavhd.com  （WordPress + UltimaTube 主题，服务端渲染 HTML）
- 首页 /page/N/：每页 30 条，共 1052 页
- 分类 /category/<slug>/（Onlyfans / Twitter / FC2 PPV / MyFans …）
- 搜索 /?s=<kw>，翻页 /page/N/?s=<kw>
- 详情 /YYYY/MM/DD/<slug>/，播放器是第三方 iframe：https://video.playerrecord.cfd/e/<code>
- 播放解析：/e/<code> 页内 <script id="so-play"> 的 JSON 给出 ad 令牌，
  再请求 /e/<code>?ad=<token> 拿到 hls（master.m3u8）。链接短时效，不可缓存。
"""
import json
import re
from urllib.parse import quote

from base.spider import Spider as BaseSpider

TIMEOUT = 20000
UA_FALLBACK = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
PLAYER_REFERER = "https://video.playerrecord.cfd/"

CARD_RE = re.compile(
    r'<article\b[^>]*class="[^"]*thumb-block[^"]*"[^>]*>(.*?)</article>', re.S
)
PAGE_RE = re.compile(r'/page/(\d+)/')
CAT_RE = re.compile(
    r'href="https?://[^/"]+/category/([^"/]+)/"[^>]*>(.*?)</a>', re.S
)
SO_PLAY_RE = re.compile(
    r'<script[^>]*id="so-play"[^>]*>(.*?)</script>', re.S
)
ISO_RE = re.compile(
    r"P(?:(\d+)D)?T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?"
)


def _text(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s or "")).strip()


def _clean_name(s):
    return (s or "").replace("$", " ").replace("#", " ").strip()


class Spider(BaseSpider):
    # ============ 初始化 ============
    def init(self, extend=""):
        opt = json.loads(extend) if extend else {}
        self.site = str(opt.get("site_url") or "").rstrip("/")
        if not self.site:
            raise ValueError("ext.site_url 必填")
        self.charset = str(opt.get("charset") or "") or None
        self.ua = str(self.net.getUserAgent() or "") or UA_FALLBACK

    # ============ 请求 ============
    def _get(self, url, referer=None):
        headers = {
            "User-Agent": self.ua,
            "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }
        if referer:
            headers["Referer"] = referer
        opts = {"timeout": TIMEOUT, "headers": headers}
        if self.charset:
            opts["buffer"] = 3
        resp = self.net.req(url, opts)

        if resp.get("error"):
            raise RuntimeError(f"请求失败: {resp.get('error')}")

        code = int(resp.get("code") or 0)
        if code >= 400:
            raise RuntimeError(f"HTTP {code}: {url}")

        content = resp.get("content")
        if content is None:
            content = ""
        if isinstance(content, (bytes, bytearray)):
            content = bytes(content).decode(self.charset or "utf-8", "replace")
        return str(content)

    # ============ 解析 ============
    def _cards(self, html):
        # 只在主列表容器内取卡片，避免侧栏/推荐位混入
        idx = html.find('class="videos-list"')
        scope = html[idx:] if idx >= 0 else html
        items = []
        seen = set()
        for body in CARD_RE.findall(scope):
            m = re.search(r'<a\b[^>]*href="([^"]+)"', body)
            if not m:
                continue
            link = m.group(1)
            if "/category/" in link or "/page/" in link:
                continue
            if link in seen:
                continue

            t = re.search(r'<span class="title">(.*?)</span>', body, re.S)
            title = _text(t.group(1)) if t else ""
            if not title:
                ta = re.search(r'<a\b[^>]*title="([^"]*)"', body)
                title = _text(ta.group(1)) if ta else ""
            if not title:
                continue

            p = re.search(
                r'<img\b[^>]*class="[^"]*video-main-thumb[^"]*"[^>]*src="([^"]+)"',
                body,
            ) or re.search(r'<img\b[^>]*src="([^"]+)"', body)
            pic = p.group(1) if p else ""
            if pic.startswith("//"):
                pic = "https:" + pic

            d = re.search(r'<span class="duration">(.*?)</span>', body, re.S)
            remark = _text(d.group(1)) if d else ""

            seen.add(link)
            items.append(
                {
                    "vod_id": link,
                    "vod_name": title,
                    "vod_pic": pic,
                    "vod_remarks": remark,
                }
            )
        return items

    @staticmethod
    def _pagecount(html, current):
        blocks = re.findall(r'<div class="[^"]*pag[^"]*"[^>]*>(.*?)</div>', html, re.S)
        nums = []
        for b in blocks:
            nums += [int(x) for x in PAGE_RE.findall(b)]
        if nums:
            return max(max(nums), current)
        return 1

    def _list(self, url, pg):
        html = self._get(url)
        items = self._cards(html)
        pagecount = self._pagecount(html, pg)
        return {
            "list": items,
            "page": pg,
            "pagecount": pagecount,
            "limit": len(items),
            "total": 0,
        }

    # ============ 分类 ============
    def homeContent(self, filter):
        html = self._get(self.site + "/")
        classes = [{"type_id": "latest", "type_name": "最新"}]
        seen = set()
        for slug, name in CAT_RE.findall(html):
            if slug in seen:
                continue
            seen.add(slug)
            label = _text(name)
            classes.append(
                {"type_id": "cat:" + slug, "type_name": label or slug.title()}
            )
        if len(classes) == 1:
            raise RuntimeError("未解析到站点分类")
        return {"class": classes}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = max(1, int(pg))
        except (TypeError, ValueError):
            pg = 1
        if tid == "latest":
            url = self.site + "/" if pg == 1 else f"{self.site}/page/{pg}/"
        elif str(tid).startswith("cat:"):
            slug = str(tid)[4:]
            base = f"{self.site}/category/{slug}/"
            url = base if pg == 1 else f"{base}page/{pg}/"
        else:
            raise RuntimeError(f"未知分类: {tid}")
        return self._list(url, pg)

    # ============ 搜索 ============
    def searchContent(self, key, quick, pg):
        try:
            pg = max(1, int(pg))
        except (TypeError, ValueError):
            pg = 1
        q = quote(str(key or ""), safe="")
        url = f"{self.site}/?s={q}" if pg == 1 else f"{self.site}/page/{pg}/?s={q}"
        return self._list(url, pg)

    # ============ 详情 ============
    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, (list, tuple)) else ids
        html = self._get(vid)

        title = ""
        m = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S)
        if m:
            title = _text(m.group(1))
        if not title:
            m = re.search(r'<meta[^>]+property="og:title"[^>]+content="([^"]*)"', html)
            title = _text(m.group(1)) if m else ""
        if not title:
            raise RuntimeError(f"详情页无标题: {vid}")

        pic = ""
        m = re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]*)"', html)
        if m:
            pic = m.group(1)

        duration = ""
        m = re.search(r'itemprop="duration"[^>]+content="([^"]*)"', html)
        if m:
            duration = self._iso_duration(m.group(1))

        year = ""
        m = re.search(r'itemprop="uploadDate"[^>]+content="([^"]*)"', html)
        if m:
            year = m.group(1)[:4]

        actors = []
        cats = []
        m = re.search(r'<article\b[^>]*class="([^"]*)"', html)
        cls = m.group(1) if m else ""
        for slug in re.findall(r"actors-([a-z0-9_\-]+)", cls):
            if slug not in actors:
                actors.append(slug)
        for slug in re.findall(r"category-([a-z0-9_\-]+)", cls):
            if slug not in cats:
                cats.append(slug)
        if not actors:
            for slug in re.findall(r'href="https?://[^/"]+/actor/([^"/]+)/?"', html):
                if slug not in actors:
                    actors.append(slug)
        if not cats:
            for slug in re.findall(r'href="https?://[^/"]+/category/([^"/]+)/?"', html):
                if slug not in cats:
                    cats.append(slug)

        embed = ""
        m = re.search(r'itemprop="embedUrl"[^>]+content="([^"]*)"', html)
        if m:
            embed = m.group(1)
        if not embed:
            m = re.search(r'<iframe[^>]+src="(https?://[^"]+/e/[^"]+)"', html)
            if m:
                embed = m.group(1)
        if not embed:
            raise RuntimeError(f"详情页未找到播放地址: {vid}")

        desc = ""
        m = re.search(r'<meta[^>]+property="og:description"[^>]+content="([^"]*)"', html)
        if m:
            desc = _text(m.group(1))

        meta = []
        if duration:
            meta.append("时长 " + duration)
        if actors:
            meta.append("演员 " + ", ".join(actors))
        if cats:
            meta.append("分类 " + ", ".join(cats))
        if year:
            meta.append("发布 " + year)

        content = desc
        if meta:
            content = (desc + "\n\n" if desc else "") + " | ".join(meta)

        vod = {
            "vod_id": vid,
            "vod_name": title,
            "vod_pic": pic,
            "vod_remarks": duration,
            "vod_year": year,
            "vod_actor": ", ".join(actors),
            "vod_content": content,
            "type_name": ", ".join(cats),
            "vod_play_from": "PornavHD",
            "vod_play_url": f"{_clean_name('播放')}${embed}",
        }
        return {"list": [vod]}

    @staticmethod
    def _iso_duration(s):
        m = ISO_RE.search(s or "")
        if not m:
            return ""
        d, h, mi, se = m.groups()
        total = (
            int(d or 0) * 86400
            + int(h or 0) * 3600
            + int(mi or 0) * 60
            + int(float(se or 0))
        )
        if total <= 0:
            return ""
        hh, rem = divmod(total, 3600)
        mm, ss = divmod(rem, 60)
        if hh:
            return f"{hh}:{mm:02d}:{ss:02d}"
        return f"{mm:02d}:{ss:02d}"

    # ============ 播放 ============
    def playerContent(self, flag, id, vipFlags):
        embed = str(id or "").strip()
        if not embed.startswith("http"):
            raise RuntimeError(f"播放参数无效: {id}")

        html = self._get(embed, referer=PLAYER_REFERER)
        data = self._so_play(html)
        if not data:
            raise RuntimeError("播放器未返回数据")

        hls = data.get("hls") or data.get("mp4") or ""
        if not hls:
            token = data.get("ad") or ""
            if token:
                sep = "&" if "?" in embed else "?"
                html2 = self._get(
                    f"{embed}{sep}ad={quote(str(token), safe='')}",
                    referer=PLAYER_REFERER,
                )
                data2 = self._so_play(html2) or {}
                hls = data2.get("hls") or data2.get("mp4") or ""

        if not hls:
            msg = data.get("error") or "播放器未给出视频地址"
            return {"parse": 0, "url": "", "msg": str(msg)}

        return {
            "parse": 0,
            "url": hls,
            "header": {
                "User-Agent": self.ua,
                "Referer": PLAYER_REFERER,
                "Origin": "https://video.playerrecord.cfd",
            },
        }

    @staticmethod
    def _so_play(html):
        m = SO_PLAY_RE.search(html or "")
        if not m:
            return {}
        try:
            obj = json.loads(m.group(1))
        except ValueError:
            return {}
        if isinstance(obj, dict):
            data = obj.get("data")
            if isinstance(data, dict):
                return data
            return obj
        return {}
