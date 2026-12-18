"""XXCosplay TVBox 源（CatVodSpider Python）。

站媒：https://xxcosplay.com/zh-CN
- 服务端渲染 HTML，无登录、无接口签名。
- 相册详情页的视频为 media.xxcosplay.com 上的直链 HLS（playlist.m3u8）。
- 相册可能只有图片；TVBox 无法播放图片，详情会在简介里注明。
"""
import json
import re
from html import unescape
from urllib.parse import quote, urljoin

from base.spider import Spider as BaseSpider

TIMEOUT = 15000
UA_FALLBACK = (
    "Mozilla/5.0 (Linux; Android 12; Pixel 6) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
)

TYPE_VIDEO = "video"
TYPE_LATEST = "latest"
VIDEO_QUERY = "视频"
TAG_LIMIT = 16

CARD_RE = re.compile(
    r'(<a\b[^>]*class="break-inside-avoid mb-4 block"[^>]*>)(.*?)</a>', re.S
)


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
    def _get(self, url):
        headers = {
            "User-Agent": self.ua,
            "Accept-Language": "zh-CN,zh;q=0.9",
        }
        opts = {"timeout": TIMEOUT, "headers": headers}
        if self.charset:
            opts["buffer"] = 3
        resp = self.net.req(url, opts)

        if resp.get("error"):
            raise RuntimeError(f"请求失败: {resp.get('error')}")

        if int(resp.get("code") or 0) == 429:
            raw = resp.get("content") or ""
            if isinstance(raw, (bytes, bytearray)):
                raw = bytes(raw).decode("utf-8", "ignore")
            cookies = re.findall(
                r'document\.cookie\s*=\s*["\']([^;"\']+)', str(raw)
            )
            if cookies:
                retry_headers = dict(headers)
                retry_headers["Cookie"] = "; ".join(cookies)
                retry_opts = {"timeout": TIMEOUT, "headers": retry_headers}
                if self.charset:
                    retry_opts["buffer"] = 3
                resp = self.net.req(url, retry_opts)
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
        return content

    # ============ 通用解析 ============
    @staticmethod
    def _clean(text):
        return re.sub(r"\s+", " ", str(text or "")).strip()

    @classmethod
    def _text(cls, raw):
        return cls._clean(unescape(re.sub(r"<[^>]+>", " ", str(raw or ""))))

    def _abs(self, url):
        url = str(url or "")
        if re.match(r"^https?://", url):
            return url
        return urljoin(self.site + "/", url)

    @staticmethod
    def _badge(body, kind):
        m = re.search(r'title="(\d+)\s+' + kind + r'"', body)
        return int(m.group(1)) if m else 0

    @staticmethod
    def _remarks(photos, videos):
        if videos and photos:
            return f"{photos}P {videos}V"
        if videos:
            return f"{videos}V"
        if photos:
            return f"图集 {photos}P"
        return ""

    @staticmethod
    def _play_line(episodes):
        parts = []
        for name, value in episodes:
            name = re.sub(r"[$#]", "", str(name)).strip() or "视频"
            parts.append(f"{name}${value}")
        return "#".join(parts)

    @staticmethod
    def _page_max(doc):
        nums = [int(x) for x in re.findall(r"[?&](?:amp;)?page=(\d+)", doc)]
        return max(nums) if nums else 0

    # ============ 列表 ============
    def _parse_list(self, doc):
        items = []
        seen = set()
        for m in CARD_RE.finditer(doc):
            open_tag, body = m.group(1), m.group(2)
            hm = re.search(r'href="([^"]+)"', open_tag)
            if not hm:
                continue
            href = unescape(hm.group(1))
            if "/albums/" not in href or href in seen:
                continue
            seen.add(href)

            pic_m = re.search(r'<img[^>]+(?:data-src|src)="([^"]+)"', body)
            title_m = re.search(r"<h3[^>]*>(.*?)</h3>", body, re.S)
            alt_m = re.search(r'<img[^>]+alt="([^"]*)"', body)

            name = self._text(title_m.group(1)) if title_m else ""
            if not name and alt_m:
                name = self._text(alt_m.group(1))
            if not name:
                name = href.rstrip("/").rsplit("/", 1)[-1]

            photos = self._badge(body, r"images?")
            videos = self._badge(body, r"videos?")
            items.append(
                {
                    "vod_id": self._abs(href),
                    "vod_name": name,
                    "vod_pic": self._abs(pic_m.group(1) if pic_m else ""),
                    "vod_remarks": self._remarks(photos, videos),
                }
            )

        if not items and re.search(r'href="[^"]*/albums/[^"]+"', doc):
            raise RuntimeError("列表解析失败：页面含相册链接但未匹配到卡片")
        return items

    def _fetch_list(self, url, pg):
        doc = self._get(url)
        items = self._parse_list(doc)
        last = self._page_max(doc)
        pagecount = max(pg, last) if items else last
        return {
            "list": items,
            "page": pg,
            "pagecount": pagecount,
            "limit": len(items),
        }

    def _list_url(self, tid, pg):
        if tid == TYPE_LATEST:
            base = self.site
            return base if pg <= 1 else f"{base}?page={pg}"

        if tid == TYPE_VIDEO:
            base = self.site + "/search?q=" + quote(VIDEO_QUERY, safe="")
            return base if pg <= 1 else f"{base}&page={pg}"

        if tid.startswith("tag:"):
            slug = tid[4:]
            base = self.site + "/tags/" + quote(slug, safe="")
            return base if pg <= 1 else f"{base}?page={pg}"

        if tid.startswith("artist:"):
            slug = tid[7:]
            base = self.site + "/artists/" + quote(slug, safe="")
            return base if pg <= 1 else f"{base}?page={pg}"

        raise ValueError(f"未知分类: {tid}")

    # ============ 分类列表 ============
    def homeContent(self, filter):
        home = self._get(self.site)
        tags_doc = self._get(self.site + "/tags")

        classes = [
            {"type_id": TYPE_VIDEO, "type_name": "视频"},
            {"type_id": TYPE_LATEST, "type_name": "最新"},
        ]

        artist_classes = self._parse_popular_artists(home)
        tag_classes = self._parse_tags(tags_doc)
        if not artist_classes:
            raise RuntimeError("首页热门 Coser 解析失败")
        if not tag_classes:
            raise RuntimeError("标签页解析失败")

        classes.extend(tag_classes)
        classes.extend(artist_classes)
        return {"class": classes}

    def _parse_popular_artists(self, doc):
        nav = re.search(
            r'<nav[^>]*aria-label="Popular artists"[^>]*>(.*?)</nav>', doc, re.S
        )
        if not nav:
            return []
        out = []
        seen = set()
        for m in re.finditer(
            r'href="[^"]*/artists/([^"]+)"[^>]*>(.*?)</a>', nav.group(1), re.S
        ):
            slug = m.group(1)
            name = self._text(m.group(2))
            if not slug or not name or slug in seen:
                continue
            seen.add(slug)
            out.append({"type_id": "artist:" + slug, "type_name": name})
        return out

    def _parse_tags(self, doc):
        out = []
        seen = set()
        for m in re.finditer(
            r'<a\b[^>]*href="[^"]*/tags/([^"]+)"[^>]*>(.*?)</a>', doc, re.S
        ):
            slug, body = m.group(1), m.group(2)
            if not slug or slug in seen:
                continue
            name_m = re.search(
                r'<p[^>]*class="[^"]*font-medium[^"]*"[^>]*>(.*?)</p>', body, re.S
            )
            name = self._text(name_m.group(1) if name_m else body)
            if not name:
                continue
            seen.add(slug)
            out.append({"type_id": "tag:" + slug, "type_name": name})
            if len(out) >= TAG_LIMIT:
                break
        return out

    def categoryContent(self, tid, pg, filter, extend):
        n = int(str(pg or 1))
        url = self._list_url(str(tid), n)
        return self._fetch_list(url, n)

    # ============ 搜索 ============
    def searchContent(self, key, quick, pg):
        n = int(str(pg or 1))
        kw = self._clean(key)
        if not kw:
            return {"list": [], "page": n, "pagecount": 0, "limit": 0}

        base = self.site + "/search?q=" + quote(kw, safe="")
        url = base if n <= 1 else f"{base}&page={n}"
        return self._fetch_list(url, n)

    # ============ 详情 ============
    def detailContent(self, ids):
        if isinstance(ids, str):
            ids = [ids]
        result = []
        for vid in ids or []:
            vid = str(vid)
            doc = self._get(self._abs(vid))
            result.append(self._detail_vod(vid, doc))
        return {"list": result}

    def _detail_vod(self, vid, doc):
        title_m = re.search(r"<h1[^>]*>(.*?)</h1>", doc, re.S)
        title = self._text(title_m.group(1)) if title_m else ""
        if not title:
            raise RuntimeError(f"详情解析失败: {vid}")

        content_start = doc.find('data-controller="lightbox"')
        head = doc[:content_start] if content_start >= 0 else doc

        artist_m = re.search(
            r'href="[^"]*/artists/([^"]+)"[^>]*>(.*?)</a>', head, re.S
        )
        artist = self._text(artist_m.group(2)) if artist_m else ""

        tag_names = []
        for tm in re.finditer(
            r'href="[^"]*/tags/([^"]+)"[^>]*>(.*?)</a>', head, re.S
        ):
            name = self._text(tm.group(2))
            if name and name not in tag_names:
                tag_names.append(name)

        desc_m = re.search(r'<meta[^>]+name="description"[^>]+content="([^"]*)"', doc)
        if not desc_m:
            desc_m = re.search(
                r'<meta[^>]+content="([^"]*)"[^>]+name="description"', doc
            )
        if desc_m:
            desc = self._text(desc_m.group(1))
        else:
            foot_m = re.search(
                r'<footer class="mt-8".*?<p[^>]*>(.*?)</p>', doc, re.S
            )
            desc = self._text(foot_m.group(1)) if foot_m else ""

        cover_m = re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]*)"', doc)
        if not cover_m:
            cover_m = re.search(
                r'<meta[^>]+content="([^"]*)"[^>]+property="og:image"', doc
            )
        if not cover_m:
            cover_m = re.search(
                r'<meta[^>]+name="twitter:image"[^>]+content="([^"]*)"', doc
            )
        if not cover_m:
            cover_m = re.search(r'<img[^>]+(?:data-src|src)="([^"]+)"', doc)
        cover = unescape(cover_m.group(1)) if cover_m else ""

        videos = []
        for vm in re.finditer(r'data-video-player-src-value="([^"]+)"', doc):
            value = unescape(vm.group(1))
            if value and value not in videos:
                videos.append(value)

        photos = len(re.findall(r" - Photo \d+", doc))
        remarks = self._remarks(photos, len(videos))

        year_m = re.search(r"(20\d{2})", title + " " + desc)
        year = year_m.group(1) if year_m else ""

        meta = []
        if photos:
            meta.append(f"{photos} 张图片")
        if videos:
            meta.append(f"{len(videos)} 个视频")
        if not videos and photos:
            content = (
                desc
                + "\n\n"
                + "，".join(meta)
                + "。该相册仅图集，TVBox 无法播放图片。"
            ).strip()
        elif meta:
            content = (desc + "\n\n" + "，".join(meta) + "。").strip()
        else:
            content = desc

        if videos:
            episodes = [(f"视频{i}", url) for i, url in enumerate(videos, 1)]
            play_from = "视频"
            play_url = self._play_line(episodes)
        else:
            play_from = ""
            play_url = ""

        return {
            "vod_id": vid,
            "vod_name": title,
            "vod_pic": cover,
            "vod_remarks": remarks,
            "vod_year": year,
            "vod_area": "",
            "vod_actor": artist,
            "vod_director": "",
            "vod_content": content,
            "type_name": " / ".join(tag_names) if tag_names else "写真",
            "vod_play_from": play_from,
            "vod_play_url": play_url,
        }

    # ============ 播放 ============
    def playerContent(self, flag, id, vipFlags):
        url = self._abs(str(id or ""))
        if not url:
            return {"parse": 0, "msg": "播放地址为空"}
        if re.search(r"\.(m3u8|mp4|flv|mkv|mpd)(\?|#|$)", url, re.I):
            return {
                "parse": 0,
                "url": url,
                "header": {"User-Agent": self.ua},
            }
        return {"parse": 0, "msg": "不支持的播放地址"}
