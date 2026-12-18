// FongMi / OK影视 / 影视仓 QuickJS Spider
// 目标站点：https://xvideo-jp.com/
// 站点是 WordPress 结构的日本 AV 聚合站，视频详情为 /archives/<数字 ID>，
// 列表页使用 /archives/<数字 ID> 链接；播放地址可能是 iframe 嵌入页或直接 m3u8/mp4。
// 本爬虫只解析公开页面，不绕过登录、付费或版权保护。

import { Spider, htmlQuery } from "catvod";

const DEFAULT_SITE = "https://xvideo-jp.com";
const REQUEST_TIMEOUT = 15000;
const UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";
const PAGE_SIZE = 24;

const CLASSES = [
    { type_id: "latest", type_name: "最新" },
    { type_id: "popular", type_name: "人气" },
    { type_id: "rising", type_name: "急上昇" },
    { type_id: "newrelease", type_name: "按发售日" },
    { type_id: "single", type_name: "单体作品" },
    { type_id: "newface", type_name: "新人AV女优" },
    { type_id: "asia", type_name: "亚洲女优" },
    { type_id: "amateur", type_name: "素人" },
    { type_id: "mikami", type_name: "三上悠亚" },
];

const CATEGORY_BASES = {
    latest: "/",
    popular: "/?sort=month",
    rising: "/?sort=week",
    newrelease: "/?sort=publish",
    single: "/archives/tag/%E5%8D%98%E4%BD%93%E4%BD%9C%E5%93%81",
    newface: "/archives/category/%E6%96%B0%E4%BA%BAav%E5%A5%B3%E5%84%AA",
    asia: "/archives/tag/%E3%82%A2%E3%82%B8%E3%82%A2%E5%A5%B3%E5%84%AA",
    amateur: "/archives/tag/%E7%B4%A0%E4%BA%BA",
    mikami: "/archives/actress/%E4%B8%89%E4%B8%8A%E6%82%A0%E4%BA%9C",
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
                selector: "a[href*='/page/'], a[href*='?page=']",
                maxRows: 400,
                fields: { href: { attribute: "href" } },
            },
        },
    });
    let max = 1;
    const rows = Array.isArray(result.pages) ? result.pages : [];
    for (const row of rows) {
        const href = String(row.href || "");
        let match = /\/page\/(\d+)(?:\/|$|\?)/i.exec(href);
        if (!match) match = /[?&]paged?=(\d+)/i.exec(href);
        if (match) {
            const value = parseInt(match[1], 10);
            if (Number.isFinite(value) && value > max) max = value;
        }
    }
    return max;
}

function listTitle(row) {
    const candidates = [
        row.title,
        row.alt,
        row.text,
    ];
    for (const value of candidates) {
        const text = clean(decodeEntities(value));
        if (text && text.length > 2) return text;
    }
    return "";
}

function parseList(html, site) {
    const result = htmlQuery(html, {
        queries: {
            links: {
                selector: "a[href*='/archives/']",
                maxRows: 700,
                fields: {
                    href: { attribute: "href" },
                    title: { attribute: "title" },
                    text: {},
                    img: { selector: "img", attribute: "src" },
                    img2: { selector: "img", attribute: "data-src" },
                    alt: { selector: "img", attribute: "alt" },
                },
            },
        },
    });

    const rows = Array.isArray(result.links) ? result.links : [];
    const byId = {};
    const order = [];
    for (const row of rows) {
        const path = toPath(row.href);
        const match = /^\/archives\/(\d+)\/?$/i.exec(path);
        if (!match) continue;
        const id = match[1];
        const title = listTitle(row);
        const pic = absoluteUrl(row.img, site) || absoluteUrl(row.img2, site);
        if (!byId[id]) {
            byId[id] = { vod_id: "/archives/" + id, vod_name: title, vod_pic: pic, vod_remarks: "" };
            order.push(id);
        } else {
            if (!byId[id].vod_pic && pic) byId[id].vod_pic = pic;
            if (!byId[id].vod_name && title) byId[id].vod_name = title;
        }
    }

    const output = [];
    for (const id of order) {
        const item = byId[id];
        if (!item.vod_name) continue;
        output.push(item);
    }
    return output;
}

function unescapeUrl(value) {
    return clean(value).replace(/\\\//g, "/").replace(/&amp;/g, "&");
}

function stripLinkTags(html) {
    return String(html || "").replace(/<a\b[^>]*>[\s\S]*?<\/a>/gi, "");
}

function extractStreams(html) {
    const text = unescapeUrl(stripLinkTags(html));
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
            if (/doubleclick|googlesyndication|googleadservices|popads|popcash/i.test(url)) continue;
            seen.add(url);
            urls.push(url);
        }
    }
    return urls;
}

function isAdUrl(url) {
    return /doubleclick|googlesyndication|googleadservices|popads|popcash|disqus|facebook\.com|twitter\.com|google\.com|googletagmanager/i.test(url);
}

function withPage(base, page, extraQuery) {
    const parts = String(base || "/").split("?");
    let path = parts[0] || "/";
    const query = [parts[1] || "", extraQuery || ""].filter(Boolean).join("&");
    const current = Math.max(1, parseInt(page, 10) || 1);
    if (current > 1) {
        if (!path.endsWith("/")) path += "/";
        path += "page/" + current + "/";
    }
    return path + (query ? "?" + query : "");
}

class XvideoJp extends Spider {
    constructor() {
        super();
        this.site = DEFAULT_SITE;
        this.sites = [DEFAULT_SITE];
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
        }
    }

    headers(referer) {
        return {
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,ja;q=0.8,en;q=0.7",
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
        const typeId = clean(type) || "latest";
        const base = CATEGORY_BASES[typeId];
        if (base == null) return "";
        return withPage(base, page, "");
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
        const path = current > 1
            ? "/page/" + current + "/?s=" + encodeURIComponent(key)
            : "/?s=" + encodeURIComponent(key);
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
        const idMatch = /^\/archives\/(\d+)\/?$/i.exec(path);
        if (!idMatch) return { list: [], msg: "缺少详情路径" };
        const canonical = "/archives/" + idMatch[1];
        const detailUrl = this.site + canonical;
        try {
            const html = await this.fetchHtml(canonical, detailUrl);
            if (!html) return { list: [], msg: "详情页无内容" };

            const result = htmlQuery(html, {
                queries: {
                    title: { selector: "h1", maxRows: 1, fields: { text: {} } },
                    title2: { selector: "meta[property='og:title']", maxRows: 1, fields: { content: { attribute: "content" } } },
                    pic: { selector: "meta[property='og:image']", maxRows: 1, fields: { content: { attribute: "content" } } },
                    desc: { selector: "meta[name='description']", maxRows: 1, fields: { content: { attribute: "content" } } },
                    iframes: { selector: "iframe", maxRows: 40, fields: { src: { attribute: "src" }, dataSrc: { attribute: "data-src" } } },
                    videos: { selector: "video", maxRows: 10, fields: { src: { attribute: "src" }, poster: { attribute: "poster" } } },
                    sources: { selector: "source", maxRows: 20, fields: { src: { attribute: "src" } } },
                },
            });

            const titleRow = (Array.isArray(result.title) && result.title[0]) || {};
            const title2Row = (Array.isArray(result.title2) && result.title2[0]) || {};
            const picRow = (Array.isArray(result.pic) && result.pic[0]) || {};
            const descRow = (Array.isArray(result.desc) && result.desc[0]) || {};
            const videoRows = Array.isArray(result.videos) ? result.videos : [];

            const title = clean(decodeEntities(titleRow.text)) || clean(decodeEntities(title2Row.content));
            let pic = absoluteUrl(picRow.content, this.site);
            if (!pic && videoRows.length) pic = absoluteUrl(videoRows[0].poster, this.site);
            const desc = clean(decodeEntities(descRow.content));

            const direct = [];
            const embeds = [];
            const seen = new Set();
            const pushDirect = function (url) {
                const u = unescapeUrl(url);
                if (!/^https?:\/\//i.test(u) || seen.has(u)) return;
                if (!/\.(m3u8|mp4)(?:\?|$)/i.test(u)) return;
                seen.add(u);
                direct.push(u);
            };
            const pushEmbed = function (url) {
                const u = unescapeUrl(url);
                if (!/^https?:\/\//i.test(u) || seen.has(u) || isAdUrl(u)) return;
                seen.add(u);
                embeds.push(u);
            };

            for (const row of (Array.isArray(result.sources) ? result.sources : [])) pushDirect(row.src);
            for (const row of videoRows) pushDirect(row.src);
            for (const u of extractStreams(html)) pushDirect(u);

            const iframeRows = Array.isArray(result.iframes) ? result.iframes : [];
            for (const row of iframeRows) {
                pushEmbed(row.src);
                pushEmbed(row.dataSrc);
            }

            const parts = [];
            for (let i = 0; i < direct.length; i++) parts.push("直链" + (i + 1) + "$" + direct[i]);
            for (let i = 0; i < embeds.length; i++) parts.push("解析" + (i + 1) + "$" + embeds[i]);

            if (!parts.length) {
                return {
                    list: [{
                        vod_id: canonical,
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
                    vod_id: canonical,
                    vod_name: title || "未知影片",
                    vod_pic: pic,
                    vod_content: desc,
                    vod_play_from: "XVIDEO-JP",
                    vod_play_url: parts.join("#"),
                }],
            };
        } catch (error) {
            return { list: [], msg: "详情解析失败：" + String(error) };
        }
    }

    playerContent(flag, id, vipFlags) {
        const url = unescapeUrl(id);
        if (/^https?:\/\//i.test(url) && /\.(m3u8|mp4)(?:\?|$)/i.test(url)) {
            return {
                parse: 0,
                jx: 0,
                url: url,
                header: { "User-Agent": UA, "Referer": this.site + "/" },
            };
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

export default class XvideoJpSpider extends XvideoJp {}
