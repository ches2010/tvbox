// FongMi / OK影视 / 影视仓 QuickJS Spider
// 目标站点：https://zh.spankbang.com/
// 站点为 SpankBang：列表/搜索为 HTML，详情页内嵌 stream_data（m3u8 与多清晰度 MP4）。
// 仅解析公开页面；内容与版权归原站点及权利人所有。

import { Spider, htmlQuery } from "catvod";

const DEFAULT_SITE = "https://zh.spankbang.com";
const PAGE_SIZE = 48;
const REQUEST_TIMEOUT = 30000;
const UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";

const COOKIE = [
    "age_pass=1",
    "pg_interstitial_v5=1",
    "pg_pop_v5=1",
    "player_quality=1080",
    "preroll_skip=1",
    "backend_version=main",
    "videos_layout=four-col",
].join("; ");

const CLASSES = [
    { type_id: "new", type_name: "最新" },
    { type_id: "popular", type_name: "热门" },
    { type_id: "trending", type_name: "趋势" },
    { type_id: "best", type_name: "最佳" },
    { type_id: "hd", type_name: "HD" },
    { type_id: "4k", type_name: "4K" },
];

function clean(value) {
    return String(value == null ? "" : value).replace(/\s+/g, " ").trim();
}

function decodeEntities(value) {
    let text = String(value == null ? "" : value);
    text = text.replace(/&#(\d+);/g, function (all, number) {
        const code = parseInt(number, 10);
        return code > 0 ? String.fromCharCode(code) : all;
    });
    text = text.replace(/&#x([0-9a-f]+);/gi, function (all, number) {
        const code = parseInt(number, 16);
        return code > 0 ? String.fromCharCode(code) : all;
    });
    return text
        .replace(/&amp;/g, "&")
        .replace(/&quot;/g, '"')
        .replace(/&#039;/g, "'")
        .replace(/&apos;/g, "'")
        .replace(/&lt;/g, "<")
        .replace(/&gt;/g, ">")
        .replace(/&nbsp;/g, " ");
}

function absoluteUrl(value, site) {
    const url = clean(value);
    if (!url) return "";
    if (/^https?:\/\//i.test(url)) return url;
    if (url.startsWith("//")) return "https:" + url;
    if (url.startsWith("/")) return site + url;
    return site + "/" + url;
}

function toPath(value) {
    const text = clean(value);
    if (!text) return "";
    const match = /^https?:\/\/[^/]+(\/.*)$/i.exec(text);
    if (match) return match[1];
    return text.startsWith("/") ? text : "";
}

function isVideoPath(path) {
    return /^\/[^/]+\/video\/[^/?#]+\/?$/i.test(String(path || ""));
}

function videoNameFromPath(path) {
    const parts = String(path || "").replace(/\/+$/, "").split("/");
    const slug = parts.length >= 4 ? parts[3] : parts[parts.length - 1];
    try {
        return decodeURIComponent(slug).replace(/\+/g, " ");
    } catch (error) {
        return slug.replace(/\+/g, " ");
    }
}

function firstSrcsetUrl(value) {
    const text = clean(value);
    if (!text) return "";
    const entries = text.split(",");
    for (const entry of entries) {
        const url = entry.trim().split(/\s+/)[0] || "";
        if (url && !/^data:/i.test(url)) return url;
    }
    return "";
}

function imageUrl(value, site) {
    const raw = clean(value);
    if (!raw || /^data:/i.test(raw)) return "";
    return absoluteUrl(raw, site);
}

function parsePageCount(html) {
    const result = htmlQuery(html, {
        queries: {
            pager: {
                selector: "div.pagination a, ul.pagination a, .pagination a",
                maxRows: 300,
                fields: {
                    href: { attribute: "href" },
                    text: {},
                },
            },
            allLinks: {
                selector: "a",
                maxRows: 1024,
                fields: {
                    href: { attribute: "href" },
                    text: {},
                },
            },
        },
    });

    let max = 0;
    const inspect = function (rows) {
        if (!Array.isArray(rows)) return;
        for (const row of rows) {
            const text = clean(row.text);
            if (!/^\d+$/.test(text)) continue;
            const href = String(row.href || "");
            if (href.indexOf("/video/") >= 0) continue;
            if (/\/(?:s|tag|new_videos|most_popular|porn|channel|playlist)\//i.test(href) || href === "#") {
                const value = parseInt(text, 10);
                if (Number.isFinite(value) && value > max) max = value;
            }
        }
    };
    inspect(result.pager);
    if (max > 0) return max;
    inspect(result.allLinks);
    return max > 0 ? max : 1;
}

function parseList(html, site) {
    const result = htmlQuery(html, {
        queries: {
            modern: {
                selector: 'div.js-video-item, div[data-testid="video-item"]',
                maxRows: 300,
                fields: {
                    href: { selector: 'a[href*="/video/"]', attribute: "href" },
                    title: { selector: "div.responsive-page > div > p > a > span" },
                    titleAlt: { selector: "a[title]", attribute: "title" },
                    titleText: { selector: 'a[href*="/video/"]' },
                    pic: { selector: "img", attribute: "data-src" },
                    picSrc: { selector: "img", attribute: "src" },
                    picSet: { selector: "img", attribute: "srcset" },
                    picAlt: { selector: "img", attribute: "alt" },
                    duration: { selector: "span.video-badge.l" },
                    durationTest: { selector: 'div[data-testid="video-item-length"]' },
                    quality: { selector: "span.video-badge.h" },
                    qualityTest: { selector: 'div[data-testid="video-item-resolution"]' },
                    views: { selector: 'span[data-test-id="views"]' },
                    rating: { selector: 'span[data-test-id="rates"]' },
                },
            },
            legacy: {
                selector: "div.video-item",
                maxRows: 300,
                fields: {
                    href: { selector: 'a[href*="/video/"]', attribute: "href" },
                    title: { selector: 'a[href*="/video/"] span' },
                    titleAlt: { selector: "a[title]", attribute: "title" },
                    titleText: { selector: 'a[href*="/video/"]' },
                    pic: { selector: "img", attribute: "data-src" },
                    picSrc: { selector: "img", attribute: "src" },
                    picSet: { selector: "img", attribute: "srcset" },
                    picAlt: { selector: "img", attribute: "alt" },
                    duration: { selector: "span.video-badge.l" },
                    durationTest: { selector: 'div[data-testid="video-item-length"]' },
                    quality: { selector: "span.video-badge.h" },
                    qualityTest: { selector: 'div[data-testid="video-item-resolution"]' },
                    views: { selector: 'span[data-test-id="views"]' },
                    rating: { selector: 'span[data-test-id="rates"]' },
                },
            },
        },
    });

    const rows = [];
    if (Array.isArray(result.modern)) rows.push(...result.modern);
    if (Array.isArray(result.legacy)) rows.push(...result.legacy);

    const output = [];
    const seen = new Set();
    for (const row of rows) {
        const path = toPath(row.href);
        if (!isVideoPath(path) || seen.has(path)) continue;

        let name = clean(decodeEntities(row.title));
        if (!name) name = clean(decodeEntities(row.titleAlt));
        if (!name) name = clean(decodeEntities(row.titleText));
        if (!name) name = clean(decodeEntities(row.picAlt));
        if (!name) name = videoNameFromPath(path);
        if (!name) continue;

        const pic = firstSrcsetUrl(row.picSet) || row.pic || row.picSrc || "";
        const duration = clean(decodeEntities(row.duration || row.durationTest));
        const quality = clean(decodeEntities(row.quality || row.qualityTest));
        const remarks = [quality, duration].filter(Boolean).join(" · ");

        seen.add(path);
        output.push({
            vod_id: path,
            vod_name: name,
            vod_pic: imageUrl(pic, site),
            vod_remarks: remarks,
        });
    }
    return output;
}

function parseStreamData(html) {
    const dataMatch = /var\s+stream_data\s*=\s*\(?(\{[\s\S]*?\})\)?\s*;/.exec(html);
    const block = dataMatch ? dataMatch[1] : html;
    const text = String(block)
        .replace(/\\\//g, "/")
        .replace(/\\u0026/gi, "&")
        .replace(/&amp;/g, "&");

    const hls = [];
    const hlsRe = /['"]m3u8['"]\s*:\s*\[\s*['"](https?:\/\/[^'"]+\.m3u8[^'"]*)['"]/i;
    const hlsMatch = hlsRe.exec(text);
    if (hlsMatch) hls.push(hlsMatch[1]);

    const mp4s = [];
    const mp4Re = /['"](240p|320p|480p|720p|1080p|4k)['"]\s*:\s*\[\s*['"](https?:\/\/[^'"]+?\.mp4[^'"]*)['"]/gi;
    let match;
    while ((match = mp4Re.exec(text)) !== null) {
        mp4s.push({ label: match[1], url: match[2] });
    }

    if (!mp4s.length) {
        const mainMatch = /['"]main['"]\s*:\s*\[\s*['"](https?:\/\/[^'"]+?\.mp4[^'"]*)['"]/i.exec(text);
        if (mainMatch) mp4s.push({ label: "MP4", url: mainMatch[1] });
    }

    const lengthMatch = /['"]length['"]\s*:\s*(\d+)/.exec(text);
    const coverMatch = /['"](?:cover_image|thumbnail)['"]\s*:\s*['"]([^'"]+)['"]/i.exec(text);
    return {
        hls: hls,
        mp4s: mp4s,
        length: lengthMatch ? parseInt(lengthMatch[1], 10) : 0,
        cover: coverMatch ? coverMatch[1] : "",
        raw: text,
    };
}

function formatDuration(seconds) {
    const value = parseInt(seconds, 10) || 0;
    if (!value) return "";
    const minutes = Math.floor(value / 60);
    const secs = value % 60;
    return minutes + ":" + (secs < 10 ? "0" : "") + secs;
}

function parseDetail(html, id, site) {
    if (/<div[^>]+class=["'][^"']*warning_process/i.test(html)) return null;

    const result = htmlQuery(html, {
        queries: {
            title: { selector: "h1", maxRows: 1, fields: { text: {} } },
            poster: { selector: "img", maxRows: 1024, fields: { src: { attribute: "src" }, alt: { attribute: "alt" } } },
            description: { selector: 'meta[name="description"]', maxRows: 1, fields: { content: { attribute: "content" } } },
            keywords: { selector: 'meta[name="keywords"]', maxRows: 1, fields: { content: { attribute: "content" } } },
            ogImage: { selector: 'meta[property="og:image"]', maxRows: 1, fields: { content: { attribute: "content" } } },
            ogTitle: { selector: 'meta[property="og:title"]', maxRows: 1, fields: { content: { attribute: "content" } } },
            author: { selector: 'p[class*="text-link-secondary"]', maxRows: 1, fields: { text: {} } },
        },
    });

    const titleRow = Array.isArray(result.title) && result.title.length ? result.title[0] : null;
    let title = clean(decodeEntities(titleRow && titleRow.text));
    if (!title) {
        const ogTitle = Array.isArray(result.ogTitle) && result.ogTitle.length ? result.ogTitle[0] : null;
        title = clean(decodeEntities(ogTitle && ogTitle.content)).replace(/\s*[-|:]\s*SpankBang.*$/i, "");
    }
    if (!title) title = videoNameFromPath(id);
    if (!title) return null;

    const description = clean(decodeEntities((Array.isArray(result.description) && result.description[0] && result.description[0].content) || ""));
    const keywords = clean(decodeEntities((Array.isArray(result.keywords) && result.keywords[0] && result.keywords[0].content) || ""));
    const author = clean(decodeEntities((Array.isArray(result.author) && result.author[0] && result.author[0].text) || ""));
    const stream = parseStreamData(html);

    let poster = clean(decodeEntities((Array.isArray(result.ogImage) && result.ogImage[0] && result.ogImage[0].content) || ""));
    if (!poster) poster = clean(stream.cover);
    if (!poster) {
        const imageRows = Array.isArray(result.poster) ? result.poster : [];
        for (const image of imageRows) {
            const src = clean(image.src);
            if (/^https?:\/\//i.test(src) && /\.(?:jpg|jpeg|png|webp)/i.test(src)) {
                poster = src;
                break;
            }
        }
    }

    return {
        vod_id: id,
        vod_name: title,
        vod_pic: absoluteUrl(poster, site),
        vod_year: "",
        vod_area: "",
        vod_actor: author,
        vod_content: description || keywords,
        vod_remarks: formatDuration(stream.length),
        type_name: "SpankBang",
        _stream: stream,
    };
}

function resolutionRank(label) {
    const value = String(label || "").toLowerCase();
    if (value === "4k") return 2160;
    const match = /^(\d+)p$/.exec(value);
    return match ? parseInt(match[1], 10) : 0;
}

function buildPlayUrl(stream) {
    const parts = [];
    const seen = new Set();

    if (stream && Array.isArray(stream.mp4s)) {
        const mp4s = stream.mp4s.slice().sort(function (a, b) {
            return resolutionRank(b.label) - resolutionRank(a.label);
        });
        for (const item of mp4s) {
            const url = clean(item.url);
            if (!url || seen.has(url)) continue;
            seen.add(url);
            parts.push(String(item.label || "MP4").toUpperCase() + "$" + url);
        }
    }

    if (stream && Array.isArray(stream.hls)) {
        for (const url of stream.hls) {
            const cleanUrl = clean(url);
            if (!cleanUrl || seen.has(cleanUrl)) continue;
            seen.add(cleanUrl);
            parts.push("HLS$" + cleanUrl);
        }
    }

    if (!parts.length) {
        const hlsMatch = /https?:\/\/[^\s"'<>]+\.m3u8(?:\?[^\s"'<>]*)?/i.exec(stream && stream.raw ? stream.raw : "");
        if (hlsMatch) parts.push("HLS$" + hlsMatch[0]);
    }
    return parts.join("#");
}

export default class SpankBang extends Spider {
    init(extend) {
        this.options = {};
        if (typeof extend === "string" && extend.trim()) {
            try {
                this.options = JSON.parse(extend) || {};
            } catch (error) {
                this.options = {};
            }
        } else if (extend && typeof extend === "object") {
            this.options = extend;
        }

        let site = clean(this.options.site) || DEFAULT_SITE;
        site = site.replace(/\/+$/, "");
        this.site = /^https?:\/\//i.test(site) ? site : "https://" + site;
        this.ua = clean(this.options.ua) || UA;
    }

    requestHeaders(referer) {
        return {
            "User-Agent": this.ua,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Cookie": COOKIE,
            "Referer": referer || (this.site + "/"),
        };
    }

    async fetchHtml(url, referer) {
        const response = await this.net.req(url, {
            headers: this.requestHeaders(referer),
            timeout: REQUEST_TIMEOUT,
            callTimeout: REQUEST_TIMEOUT + 15000,
        });
        if (response.error) throw new Error(String(response.error));

        const code = response.code;
        if (code === 404) return "";
        if (code < 200 || code >= 300) throw new Error("HTTP " + code);
        return String(response.content == null ? "" : response.content);
    }

    async homeContent(filter) {
        const classes = CLASSES.map(function (item) {
            return { type_id: item.type_id, type_name: item.type_name };
        });
        return filter ? { class: classes, filters: {} } : { class: classes };
    }

    async homeVideoContent() {
        let html = "";
        try {
            html = await this.fetchHtml(this.site + "/");
        } catch (error) {
            // 根路径偶发 403，退回 /new_videos/
            html = await this.fetchHtml(this.site + "/new_videos/");
        }
        return { list: parseList(html, this.site).slice(0, 48) };
    }

    categoryUrl(type, page) {
        const p = Math.max(1, parseInt(page, 10) || 1);
        if (type === "new") return this.site + "/new_videos/" + (p > 1 ? p + "/" : "");
        if (type === "popular") return this.site + "/most_popular/" + (p > 1 ? p + "/" : "");
        if (type === "trending") return this.site + "/s/trending/" + (p > 1 ? p + "/" : "");
        if (type === "best") return this.site + "/s/best/" + (p > 1 ? p + "/" : "");
        if (type === "hd") return this.site + "/new_videos/" + (p > 1 ? p + "/" : "") + "?q=hd";
        if (type === "4k") return this.site + "/new_videos/" + (p > 1 ? p + "/" : "") + "?q=uhd";
        return "";
    }

    async categoryContent(tid, pg) {
        const typeId = String(tid == null ? "" : tid);
        const page = Math.max(1, parseInt(pg, 10) || 1);
        const url = this.categoryUrl(typeId, page);
        if (!url) return { list: [], page: page, pagecount: 1, limit: PAGE_SIZE };
        const html = await this.fetchHtml(url);
        const list = parseList(html, this.site);
        return {
            list: list,
            page: page,
            pagecount: list.length || page > 1 ? parsePageCount(html) : 1,
            limit: PAGE_SIZE,
        };
    }

    searchUrl(keyword, page) {
        const p = Math.max(1, parseInt(page, 10) || 1);
        const key = encodeURIComponent(keyword).replace(/%20/g, "+");
        // 首页路径 /s/<kw>/ 会 403，必须带页码 /s/<kw>/1/
        return this.site + "/s/" + key + "/" + p + "/";
    }

    async searchContent(key, quick, pg) {
        const keyword = clean(key);
        if (!keyword) return { list: [], page: 1, pagecount: 1, limit: PAGE_SIZE };
        const page = Math.max(1, parseInt(pg, 10) || 1);
        const html = await this.fetchHtml(this.searchUrl(keyword, page));
        const list = parseList(html, this.site);
        return {
            list: list,
            page: page,
            pagecount: list.length || page > 1 ? parsePageCount(html) : 1,
            limit: PAGE_SIZE,
        };
    }

    async detailContent(ids) {
        const list = [];
        const values = Array.isArray(ids) ? ids : [ids];
        let lastError = null;
        for (const value of values) {
            let path = toPath(value);
            if (!path) {
                const raw = clean(value);
                if (raw.startsWith("/")) path = raw;
                else if (/^https?:\/\//i.test(raw)) path = toPath(raw);
            }
            if (!path) continue;

            const detailUrl = this.site + path;
            try {
                const html = await this.fetchHtml(detailUrl);
                if (!html) continue;
                const detail = parseDetail(html, path, this.site);
                if (!detail) continue;

                const playUrl = buildPlayUrl(detail._stream);
                delete detail._stream;
                if (!playUrl) continue;

                detail.vod_play_from = "SpankBang";
                detail.vod_play_url = playUrl;
                list.push(detail);
            } catch (error) {
                // 单个详情失败不阻断同批其他条目，但保留原因。
                lastError = error;
            }
        }
        if (!list.length) {
            const reason = lastError && (lastError.message || lastError);
            return { list: [], msg: reason ? "详情或播放地址获取失败：" + reason : "详情或播放地址获取失败" };
        }
        return { list: list };
    }

    playerContent(flag, id) {
        const url = clean(id);
        if (!/^https?:\/\//i.test(url)) return { parse: 0, jx: 0, msg: "无效播放地址" };
        return {
            parse: 0,
            jx: 0,
            url: url,
            header: {
                "User-Agent": this.ua,
                "Referer": this.site + "/",
            },
        };
    }
}
