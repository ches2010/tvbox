// FongMi / OK影视 / 影视仓 QuickJS Spider
// 目标站点：https://www.javmost.ws/
// 站点是 WordPress 主题的 JAV 内容站，列表为 article 卡片，详情页播放器为
// iframe 或 .avmp[data-links] 嵌入页。部分嵌入页（sadie-shop.site/e/<id>）
// 可通过 /stream?id=<id> 取得直链 m3u8；其余嵌入页交给 TVBox 解析或 WebView。
// 不绕过登录、付费或版权保护。

import { Spider, htmlQuery } from "catvod";

const DEFAULT_SITE = "https://www.javmost.ws";
const FALLBACK_SITE = "https://www.javmost.tv";
const REQUEST_TIMEOUT = 15000;
const UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";
const PAGE_SIZE = 24;

const CLASSES = [
    { type_id: "latest", type_name: "最新" },
    { type_id: "jav", type_name: "JAV" },
    { type_id: "4hr", type_name: "4HR" },
    { type_id: "amateur", type_name: "Amateur" },
    { type_id: "prank", type_name: "Prank" },
    { type_id: "uncensored", type_name: "无码" },
];

const CATEGORY_SLUGS = {
    latest: "",
    jav: "jav",
    "4hr": "4hr",
    amateur: "amateur",
    prank: "prank",
    uncensored: "uncensored",
};

function clean(value) {
    return String(value == null ? "" : value).replace(/\s+/g, " ").trim();
}

function decodeEntities(value) {
    return String(value == null ? "" : value)
        .replace(/&#(\d+);/g, function (all, number) {
            const code = parseInt(number, 10);
            return code > 0 ? String.fromCharCode(code) : all;
        })
        .replace(/&#x([0-9a-f]+);/gi, function (all, number) {
            const code = parseInt(number, 16);
            return code > 0 ? String.fromCharCode(code) : all;
        })
        .replace(/&amp;/g, "&")
        .replace(/&quot;/g, '"')
        .replace(/&#039;/g, "'")
        .replace(/&apos;/g, "'")
        .replace(/&lt;/g, "<")
        .replace(/&gt;/g, ">")
        .replace(/&nbsp;/g, " ");
}

function stripSite(value) {
    let site = clean(value).replace(/\/+$/, "");
    if (!/^https?:\/\//i.test(site)) site = "https://" + site;
    return site.replace(/\/+$/, "");
}

function absoluteUrl(value, site) {
    const url = clean(decodeEntities(value));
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

function parsePageCount(html) {
    const result = htmlQuery(html, {
        queries: {
            pages: {
                selector: "a[href*='/page/']",
                maxRows: 400,
                fields: { href: { attribute: "href" } },
            },
        },
    });
    let max = 1;
    const rows = Array.isArray(result.pages) ? result.pages : [];
    for (const row of rows) {
        const href = String(row.href || "");
        const match = /\/page\/(\d+)(?:\/|$|\?)/i.exec(href);
        if (match) {
            const value = parseInt(match[1], 10);
            if (Number.isFinite(value) && value > max) max = value;
        }
    }
    return max;
}

function isDetailPath(path) {
    if (!path) return false;
    if (/^\/(category|tag|page|wp-json|wp-content|wp-admin|author)\//i.test(path)) return false;
    return /^\/[^/?#]+\/?$/.test(path);
}

function parseList(html, site) {
    const result = htmlQuery(html, {
        queries: {
            cards: {
                selector: "article",
                maxRows: 120,
                fields: {
                    href: { selector: "h2 a, h3 a, .entry-title a", attribute: "href" },
                    title: { selector: "h2 a, h3 a, .entry-title a" },
                    title2: { selector: ".entry-title" },
                    pic: { selector: ".entry-thumbnail a", attribute: "data-background" },
                    pic2: { selector: ".entry-thumbnail img", attribute: "src" },
                    info: { selector: ".entry-meta" },
                },
            },
        },
    });

    const rows = Array.isArray(result.cards) ? result.cards : [];
    const output = [];
    const seen = new Set();
    for (const row of rows) {
        const path = toPath(row.href);
        if (!isDetailPath(path) || seen.has(path)) continue;
        const title = clean(decodeEntities(row.title)) || clean(decodeEntities(row.title2));
        if (!title) continue;
        const pic = absoluteUrl(row.pic, site) || absoluteUrl(row.pic2, site);
        seen.add(path);
        output.push({
            vod_id: path,
            vod_name: title,
            vod_pic: pic,
            vod_remarks: clean(decodeEntities(row.info)).slice(0, 80),
        });
    }
    return output;
}

function extractUrls(value) {
    const text = clean(value).replace(/[|,;]+/g, " ");
    if (!text) return [];
    const result = [];
    const re = /https?:\/\/[^\s,;"']+/gi;
    let match;
    while ((match = re.exec(text)) !== null) result.push(match[0]);
    return result;
}

function unescapeUrl(value) {
    return clean(value).replace(/\\\//g, "/").replace(/&amp;/g, "&");
}

function extractStreams(html) {
    // 详情页会把视频 URL 自动生成为标签链接，先去掉 <a>...</a>，避免把标签地址当成播放地址。
    const stripped = String(html || "").replace(/<a\b[^>]*>[\s\S]*?<\/a>/gi, "");
    const text = unescapeUrl(stripped);
    const urls = [];
    const seen = new Set();
    const patterns = [
        /https?:\/\/[^"'\\\s<>]+\.m3u8(?:\?[^"'\\\s<>]*)?/gi,
        /https?:\/\/[^"'\\\s<>]+\.mp4(?:\?[^"'\\\s<>]*)?/gi,
    ];
    for (const re of patterns) {
        let match;
        while ((match = re.exec(text)) !== null) {
            const url = clean(match[0]);
            if (!url || seen.has(url)) continue;
            if (/doubleclick|googlesyndication|googleadservices/i.test(url)) continue;
            seen.add(url);
            urls.push(url);
        }
    }
    return urls;
}

function isAdUrl(url) {
    return /doubleclick|googlesyndication|googleadservices|popads|popcash|disqus|facebook\.com|twitter\.com|google\.com/i.test(url);
}

class JavMost extends Spider {
    constructor() {
        super();
        this.site = DEFAULT_SITE;
        this.sites = [DEFAULT_SITE, FALLBACK_SITE];
        this.activeSite = DEFAULT_SITE;
    }

    init(ext) {
        let config = {};
        if (ext && typeof ext === "object") {
            config = ext;
        } else if (typeof ext === "string" && ext.trim()) {
            try {
                config = JSON.parse(ext);
            } catch (error) {
                config = {};
            }
        }
        if (config.site) {
            this.site = stripSite(config.site);
            this.activeSite = this.site;
            this.sites = [this.site];
            if (this.site !== FALLBACK_SITE) this.sites.push(FALLBACK_SITE);
            if (this.site !== DEFAULT_SITE && this.site !== FALLBACK_SITE) this.sites.push(DEFAULT_SITE);
        }
    }

    headers(referer) {
        return {
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Referer": referer || (this.activeSite + "/"),
        };
    }

    async request(path, referer) {
        const active = this.activeSite;
        const candidates = [active].concat(this.sites.filter(function (item) { return item !== active; }));
        let lastError = "";
        for (const site of candidates) {
            const url = /^https?:\/\//i.test(path) ? path : site + path;
            let response;
            try {
                response = await this.net.req(url, {
                    headers: this.headers(referer || (site + "/")),
                    timeout: REQUEST_TIMEOUT,
                    callTimeout: REQUEST_TIMEOUT + 15000,
                });
            } catch (error) {
                lastError = String(error);
                continue;
            }
            if (!response || response.error) {
                lastError = String((response && response.error) || "network");
                continue;
            }
            if (response.code === 404) return { code: 404, content: "", headers: {} };
            if (response.code < 200 || response.code >= 300) {
                lastError = "HTTP " + response.code;
                continue;
            }
            this.activeSite = site;
            this.site = site;
            return {
                code: response.code,
                content: String(response.content == null ? "" : response.content),
                headers: response.headers || {},
            };
        }
        throw new Error(lastError || "request failed");
    }

    async fetchHtml(path, referer) {
        const result = await this.request(path, referer);
        return result.code === 404 ? "" : result.content;
    }

    homeContent(filter) {
        const classes = CLASSES.map(function (item) {
            return { type_id: item.type_id, type_name: item.type_name };
        });
        return filter ? { class: classes, filters: {} } : { class: classes };
    }

    async homeVideoContent() {
        try {
            const html = await this.fetchHtml("/");
            return { list: parseList(html, this.site) };
        } catch (error) {
            return { list: [] };
        }
    }

    categoryUrl(type, page) {
        const current = Math.max(1, parseInt(page, 10) || 1);
        const typeId = clean(type) || "latest";
        if (typeId === "latest") {
            return current > 1 ? "/page/" + current + "/" : "/";
        }
        const slug = CATEGORY_SLUGS[typeId];
        if (slug == null) return "";
        if (!slug) return current > 1 ? "/page/" + current + "/" : "/";
        return current > 1 ? "/category/" + slug + "/page/" + current + "/" : "/category/" + slug + "/";
    }

    async categoryContent(type, page, filter, extend) {
        const current = Math.max(1, parseInt(page, 10) || 1);
        const path = this.categoryUrl(type, current);
        if (!path) return { page: current, pagecount: 1, limit: PAGE_SIZE, total: 0, list: [] };
        const html = await this.fetchHtml(path);
        return {
            page: current,
            pagecount: parsePageCount(html),
            limit: PAGE_SIZE,
            total: 0,
            list: parseList(html, this.site),
        };
    }

    async searchContent(keyword, quick, page) {
        const current = Math.max(1, parseInt(page, 10) || 1);
        const key = clean(keyword);
        if (!key) return { page: current, pagecount: 1, limit: PAGE_SIZE, total: 0, list: [] };
        const base = "/?s=" + encodeURIComponent(key);
        const path = current > 1 ? "/page/" + current + "/?s=" + encodeURIComponent(key) : base;
        const html = await this.fetchHtml(path);
        return {
            page: current,
            pagecount: parsePageCount(html),
            limit: PAGE_SIZE,
            total: 0,
            list: parseList(html, this.site),
        };
    }

    async detailContent(ids) {
        const raw = clean(Array.isArray(ids) ? ids[0] : ids);
        const path = toPath(raw) || raw;
        if (!isDetailPath(path)) return { list: [], msg: "缺少详情路径" };
        const detailUrl = this.site + path;
        try {
            const html = await this.fetchHtml(path, detailUrl);
            if (!html) return { list: [], msg: "详情页无内容" };

            const result = htmlQuery(html, {
                queries: {
                    title: { selector: "h1.entry-title", maxRows: 1, fields: { text: {} } },
                    title2: { selector: "meta[property='og:title']", maxRows: 1, fields: { content: { attribute: "content" } } },
                    pic: { selector: "meta[property='og:image']", maxRows: 1, fields: { content: { attribute: "content" } } },
                    pic2: { selector: ".entry-content img", maxRows: 1, fields: { src: { attribute: "src" } } },
                    desc: { selector: "meta[name='description']", maxRows: 1, fields: { content: { attribute: "content" } } },
                    avmp: { selector: ".avmp", maxRows: 20, fields: { links: { attribute: "data-links" } } },
                    iframes: { selector: "iframe", maxRows: 30, fields: { src: { attribute: "src" }, dataSrc: { attribute: "data-src" } } },
                    videos: { selector: "video", maxRows: 10, fields: { src: { attribute: "src" }, poster: { attribute: "poster" } } },
                    sources: { selector: "source", maxRows: 20, fields: { src: { attribute: "src" } } },
                },
            });

            const titleRow = (Array.isArray(result.title) && result.title[0]) || {};
            const title2Row = (Array.isArray(result.title2) && result.title2[0]) || {};
            const picRow = (Array.isArray(result.pic) && result.pic[0]) || {};
            const pic2Row = (Array.isArray(result.pic2) && result.pic2[0]) || {};
            const descRow = (Array.isArray(result.desc) && result.desc[0]) || {};

            const title = clean(decodeEntities(titleRow.text)) || clean(decodeEntities(title2Row.content));
            const pic = absoluteUrl(picRow.content, this.site) || absoluteUrl(pic2Row.src, this.site);
            const desc = clean(decodeEntities(descRow.content));

            const candidates = [];
            const seen = new Set();
            const push = function (url, label) {
                let u = unescapeUrl(url);
                if (!/^https?:\/\//i.test(u)) return;
                if (isAdUrl(u) || seen.has(u)) return;
                seen.add(u);
                candidates.push({ url: u, label: label || "" });
            };

            const avmpRows = Array.isArray(result.avmp) ? result.avmp : [];
            for (const row of avmpRows) {
                for (const url of extractUrls(row.links)) push(url, "");
            }
            const iframeRows = Array.isArray(result.iframes) ? result.iframes : [];
            for (const row of iframeRows) {
                push(row.src, "");
                push(row.dataSrc, "");
            }
            const sourceRows = Array.isArray(result.sources) ? result.sources : [];
            for (const row of sourceRows) push(row.src, "");
            for (const url of extractStreams(html)) push(url, "直链");

            const direct = [];
            const embeds = [];
            for (const item of candidates) {
                if (/\.(m3u8|mp4)(?:\?|$)/i.test(item.url)) direct.push(item);
                else embeds.push(item);
            }

            const parts = [];
            for (let i = 0; i < direct.length; i++) {
                parts.push((direct[i].label || ("直链" + (i + 1))) + "$" + direct[i].url);
            }
            for (let i = 0; i < embeds.length; i++) {
                parts.push((embeds[i].label || ("线路" + (i + 1))) + "$" + embeds[i].url);
            }

            if (!parts.length) {
                return {
                    list: [{
                        vod_id: path,
                        vod_name: title || "未知影片",
                        vod_pic: pic,
                        vod_content: desc,
                        vod_play_from: "",
                        vod_play_url: "",
                    }],
                    msg: "详情页没有识别到播放地址",
                };
            }

            return {
                list: [{
                    vod_id: path,
                    vod_name: title || "未知影片",
                    vod_pic: pic,
                    vod_content: desc,
                    vod_play_from: "JavMost",
                    vod_play_url: parts.join("#"),
                }],
            };
        } catch (error) {
            return { list: [], msg: "详情解析失败：" + String(error) };
        }
    }

    async resolveSadie(url) {
        const match = /sadie-shop\.site\/e\/([A-Za-z0-9_-]+)/i.exec(url);
        if (!match) return "";
        const api = "https://sadie-shop.site/stream?id=" + encodeURIComponent(match[1]);
        try {
            const response = await this.net.req(api, {
                headers: {
                    "User-Agent": UA,
                    "Accept": "application/json,text/plain,*/*",
                    "Referer": url,
                },
                timeout: REQUEST_TIMEOUT,
                callTimeout: REQUEST_TIMEOUT + 10000,
            });
            if (!response || response.error || response.code !== 200) return "";
            const data = JSON.parse(String(response.content || "{}"));
            const media = data && data.media ? data.media : {};
            return media.stream ? String(media.stream) : "";
        } catch (error) {
            return "";
        }
    }

    async playerContent(flag, id, vipFlags) {
        const url = unescapeUrl(id);
        if (/^https?:\/\//i.test(url) && /\.(m3u8|mp4)(?:\?|$)/i.test(url)) {
            return {
                parse: 0,
                jx: 0,
                url: url,
                header: { "User-Agent": UA, "Referer": this.site + "/" },
            };
        }
        if (/^https?:\/\//i.test(url) && /sadie-shop\.site\/e\//i.test(url)) {
            const direct = await this.resolveSadie(url);
            if (direct) {
                return {
                    parse: 0,
                    jx: 0,
                    url: direct,
                    header: { "User-Agent": UA, "Referer": url },
                };
            }
        }
        if (/^https?:\/\//i.test(url)) {
            return {
                parse: 1,
                jx: 1,
                url: url,
                header: { "User-Agent": UA, "Referer": this.site + "/" },
            };
        }
        return { parse: 0, jx: 0, url: "", msg: "无效播放地址" };
    }
}

export default class JavMostSpider extends JavMost {}
