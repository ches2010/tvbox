// FongMi / OK影视 / 影视仓 QuickJS Spider
// 目标站点：https://www.aidrama.net/
// 站点公开 URL：/dramas、/genres/<genre>、/providers/<provider>、
// /drama/<slug>、/drama/<slug>/episode-<n>/watch。
// 本文件只解析站点公开页面，不绕过登录、付费或版权保护。

import { Spider, htmlQuery } from "catvod";

const DEFAULT_SITE = "https://www.aidrama.net";
const FALLBACK_SITE = "https://aidrama.net";
const REQUEST_TIMEOUT = 20000;
const UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";
const PAGE_SIZE = 24;

const CLASSES = [
    { type_id: "home", type_name: "首页", path: "/" },
    { type_id: "dramas", type_name: "全部短剧", path: "/dramas" },
    { type_id: "romance", type_name: "Romance", path: "/genres/romance" },
    { type_id: "female", type_name: "Female", path: "/genres/female" },
    { type_id: "drame", type_name: "Drame", path: "/genres/drame" },
    { type_id: "fantasy", type_name: "Fantasy", path: "/genres/fantasy" },
    { type_id: "science-fiction", type_name: "Science-Fiction", path: "/genres/science-fiction" },
    { type_id: "action", type_name: "Action", path: "/genres/action" },
    { type_id: "ceo", type_name: "CEO", path: "/genres/ceo" },
    { type_id: "dramabox", type_name: "DramaBox", path: "/providers/dramabox" },
    { type_id: "shortmax", type_name: "ShortMax", path: "/providers/shortmax" },
    { type_id: "reelshort", type_name: "ReelShort", path: "/providers/reelshort" },
    { type_id: "vibeshort", type_name: "VibeShort", path: "/providers/vibeshort" },
    { type_id: "netshort", type_name: "NetShort", path: "/providers/netshort" },
    { type_id: "blinkdrama", type_name: "BlinkDrama", path: "/providers/blinkdrama" },
    { type_id: "shortical", type_name: "Shortical", path: "/providers/shortical" },
    { type_id: "goodshort", type_name: "GoodShort", path: "/providers/goodshort" },
    { type_id: "flickreels", type_name: "FlickReels", path: "/providers/flickreels" },
];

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
    let url = clean(decodeEntities(value));
    if (!url) return "";
    if (url.startsWith("//")) url = "https:" + url;
    if (/^https?:\/\//i.test(url)) return url;
    if (url.startsWith("/")) return site + url;
    return site + "/" + url;
}

function toPath(value) {
    const text = clean(value);
    const match = /^https?:\/\/[^/]+(\/.*)$/i.exec(text);
    if (match) return match[1];
    return text.startsWith("/") ? text : "/" + text;
}

function firstText(value) {
    if (Array.isArray(value)) value = value.length ? value[0] : "";
    if (value && typeof value === "object") {
        return value.content || value.text || value.src || value.value || "";
    }
    return value || "";
}

function formatDuration(value) {
    const text = clean(value);
    if (!text) return "";
    if (/^\d+$/.test(text)) {
        const seconds = parseInt(text, 10);
        if (!Number.isFinite(seconds)) return "";
        const minutes = Math.floor(seconds / 60);
        const rest = seconds % 60;
        return (minutes < 10 ? "0" : "") + minutes + ":" + (rest < 10 ? "0" : "") + rest;
    }
    return text;
}

function parseEpisodesFromText(value) {
    const match = /(\d{1,4})\s*(?:Episodes?|集|話|话)/i.exec(clean(value));
    return match ? match[1] : "";
}

function parseList(html, site) {
    const result = htmlQuery(html, {
        queries: {
            links: {
                selector: "a[href]",
                maxRows: 3500,
                fields: {
                    href: { attribute: "href" },
                    title: { attribute: "title" },
                    text: {},
                    img: { selector: "img", attribute: "data-src" },
                    img2: { selector: "img", attribute: "src" },
                    img3: { selector: "img", attribute: "data-original" },
                    alt: { selector: "img", attribute: "alt" },
                },
            },
        },
    });
    const rows = Array.isArray(result.links) ? result.links : [];
    const output = [];
    const seen = new Set();
    for (const row of rows) {
        const href = clean(decodeEntities(row.href));
        const path = toPath(href);
        // 只接受 /drama/<slug> 或 /drama/<slug>/watch，避免把分集链接当成剧集。
        if (!/^\/drama\/[^/?#]+\/?(?:watch)?\/?$/i.test(path)) continue;
        const id = path.replace(/\/+$/, "") || path;
        if (seen.has(id)) continue;
        const title = clean(decodeEntities(row.title)) || clean(decodeEntities(row.alt)) || clean(decodeEntities(row.text));
        if (!title) continue;
        const pic = absoluteUrl(row.img, site) || absoluteUrl(row.img2, site) || absoluteUrl(row.img3, site);
        const episodes = parseEpisodesFromText(row.text) || parseEpisodesFromText(row.title);
        seen.add(id);
        output.push({
            vod_id: id,
            vod_name: title,
            vod_pic: pic,
            vod_remarks: episodes ? episodes + " 集" : "",
        });
    }
    return output;
}

function parsePageCount(html, current, listLength) {
    let max = 0;
    const result = htmlQuery(html, {
        queries: {
            pages: {
                selector: "a[href*='page=']",
                maxRows: 400,
                fields: { href: { attribute: "href" } },
            },
        },
    });
    const rows = Array.isArray(result.pages) ? result.pages : [];
    for (const row of rows) {
        const href = decodeEntities(row.href);
        const re = /[?&]page=(\d+)/gi;
        let match;
        while ((match = re.exec(href)) !== null) {
            const n = parseInt(match[1], 10);
            if (Number.isFinite(n) && n > max) max = n;
        }
    }
    if (max > 0) return Math.max(max, current);
    return listLength >= PAGE_SIZE ? 9999 : current;
}

function parseDetailMeta(html, site) {
    const result = htmlQuery(html, {
        queries: {
            h1: { selector: "h1", maxRows: 1, fields: { text: {} } },
            ogTitle: { selector: "meta[property='og:title']", maxRows: 1, fields: { content: { attribute: "content" } } },
            ogImage: { selector: "meta[property='og:image']", maxRows: 1, fields: { content: { attribute: "content" } } },
            desc: { selector: "meta[name='description']", maxRows: 1, fields: { content: { attribute: "content" } } },
            ogDesc: { selector: "meta[property='og:description']", maxRows: 1, fields: { content: { attribute: "content" } } },
            published: { selector: "meta[property='article:published_time']", maxRows: 1, fields: { content: { attribute: "content" } } },
        },
    });
    let title = clean(decodeEntities(firstText(result.h1)));
    if (!title) title = clean(decodeEntities(firstText(result.ogTitle)));
    title = title.replace(/\s*[-|–]\s*AI Drama\s*$/i, "").trim();
    let image = clean(decodeEntities(firstText(result.ogImage)));
    if (image) image = absoluteUrl(image, site);
    const desc = clean(decodeEntities(firstText(result.desc)))
        || clean(decodeEntities(firstText(result.ogDesc)));
    const published = clean(decodeEntities(firstText(result.published)));
    const yearMatch = /(20\d{2})/.exec(published);
    return { title: title, image: image, desc: desc, year: yearMatch ? yearMatch[1] : "" };
}

function episodeFromPath(path, slug) {
    const escaped = String(slug || "").replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    let match = new RegExp("^/drama/" + escaped + "/episode-(\\d+)(?:/watch)?/?$", "i").exec(path);
    if (!match) return null;
    const number = parseInt(match[1], 10);
    return { number: number, label: "第" + number + "集" };
}

function collectEpisodes(html, site, detailPath) {
    const match = /^\/drama\/([^/]+)/i.exec(detailPath);
    const slug = match ? match[1] : "";
    if (!slug) return [];
    const result = htmlQuery(html, {
        queries: {
            links: {
                selector: "a[href*='/drama/']",
                maxRows: 800,
                fields: {
                    href: { attribute: "href" },
                    text: {},
                    title: { attribute: "title" },
                },
            },
        },
    });
    const rows = Array.isArray(result.links) ? result.links : [];
    const byNumber = {};
    for (const row of rows) {
        const path = toPath(clean(decodeEntities(row.href))).replace(/\/+$/, "");
        const episode = episodeFromPath(path, slug);
        if (!episode) continue;
        if (!byNumber[episode.number]) {
            byNumber[episode.number] = {
                number: episode.number,
                label: episode.label,
                url: absoluteUrl(path, site),
            };
        }
    }
    const list = Object.keys(byNumber).map(function (key) { return byNumber[key]; });
    list.sort(function (a, b) { return a.number - b.number; });
    return list;
}

function stripLinkTags(html) {
    return String(html || "").replace(/<a\b[^>]*>[\s\S]*?<\/a>/gi, "");
}

function unescapeText(value) {
    return String(value == null ? "" : value)
        .replace(/\\\//g, "/")
        .replace(/\\u002F/gi, "/")
        .replace(/\\u0026/gi, "&")
        .replace(/&amp;/g, "&");
}

function addDirect(list, seen, value) {
    let url = clean(decodeEntities(value));
    if (!url) return;
    url = unescapeText(url).replace(/^["']|["']$/g, "");
    if (url.startsWith("//")) url = "https:" + url;
    if (!/^https?:\/\//i.test(url)) return;
    if (!/\.(m3u8|mp4)(?:\?|$)/i.test(url)) return;
    if (/doubleclick|googlesyndication|googleadservices|popads/i.test(url)) return;
    if (seen.has(url)) return;
    seen.add(url);
    list.push(url);
}

function parseSources(html) {
    const text = unescapeText(String(html || ""));
    const direct = [];
    const embeds = [];
    const seenDirect = new Set();
    const seenEmbed = new Set();

    const addEmbed = function (value) {
        let url = clean(decodeEntities(value));
        if (!url) return;
        if (url.startsWith("//")) url = "https:" + url;
        if (!/^https?:\/\//i.test(url)) return;
        if (/\.(m3u8|mp4)(?:\?|$)/i.test(url)) {
            addDirect(direct, seenDirect, url);
            return;
        }
        if (seenEmbed.has(url)) return;
        seenEmbed.add(url);
        embeds.push(url);
    };

    // video/source 直接地址
    const video = htmlQuery(html, {
        queries: {
            sources: {
                selector: "video[src], video source[src], source[src]",
                maxRows: 40,
                fields: { src: { attribute: "src" } },
            },
            iframes: {
                selector: "iframe[src]",
                maxRows: 30,
                fields: { src: { attribute: "src" } },
            },
        },
    });
    const sourceRows = Array.isArray(video.sources) ? video.sources : [];
    for (const row of sourceRows) addDirect(direct, seenDirect, row.src);
    const iframeRows = Array.isArray(video.iframes) ? video.iframes : [];
    for (const row of iframeRows) addEmbed(row.src);

    // 脚本/JSON-LD 里的 m3u8/mp4
    const stripped = stripLinkTags(text);
    const patterns = [
        /https?:\/\/[^"'\\\s<>]+\.m3u8(?:\?[^"'\\\s<>]*)?/gi,
        /https?:\/\/[^"'\\\s<>]+\.mp4(?:\?[^"'\\\s<>]*)?/gi,
    ];
    for (const re of patterns) {
        let match;
        while ((match = re.exec(stripped)) !== null) addDirect(direct, seenDirect, match[0]);
    }

    // 部分播放器把地址放在 data-* 属性中。
    const dataResult = htmlQuery(html, {
        queries: {
            data: {
                selector: "[data-src], [data-video-url], [data-file], [data-url]",
                maxRows: 80,
                fields: {
                    a: { attribute: "data-src" },
                    b: { attribute: "data-video-url" },
                    c: { attribute: "data-file" },
                    d: { attribute: "data-url" },
                },
            },
        },
    });
    const dataRows = Array.isArray(dataResult.data) ? dataResult.data : [];
    for (const row of dataRows) {
        addDirect(direct, seenDirect, row.a);
        addDirect(direct, seenDirect, row.b);
        addDirect(direct, seenDirect, row.c);
        addDirect(direct, seenDirect, row.d);
    }

    direct.sort(function (a, b) {
        const am = /master\.m3u8/i.test(a) ? 0 : 1;
        const bm = /master\.m3u8/i.test(b) ? 0 : 1;
        return am - bm;
    });
    return { direct: direct, embeds: embeds };
}

class AIDrama extends Spider {
    constructor() {
        super();
        this.site = DEFAULT_SITE;
        this.fallback = FALLBACK_SITE;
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
        if (config.site) this.site = stripSite(config.site);
        if (config.fallback) this.fallback = stripSite(config.fallback);
    }

    headers(referer) {
        return {
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8",
            "Referer": referer || (this.site + "/"),
        };
    }

    async getText(path, site, referer) {
        const target = site || this.site;
        const url = /^https?:\/\//i.test(path) ? path : target + path;
        try {
            const response = await this.net.req(url, {
                headers: this.headers(referer || (target + "/")),
                timeout: REQUEST_TIMEOUT,
                callTimeout: REQUEST_TIMEOUT + 12000,
            });
            if (!response || response.error) return { code: 0, text: "", error: String((response && response.error) || "network") };
            return { code: response.code, text: String(response.content == null ? "" : response.content), error: "" };
        } catch (error) {
            return { code: 0, text: "", error: String(error) };
        }
    }

    async getHtml(path, referer) {
        let result = await this.getText(path, this.site, referer);
        if ((!result.text || result.code < 200 || result.code >= 300) && this.fallback && this.fallback !== this.site) {
            const retry = await this.getText(path, this.fallback, referer);
            if (retry.text) result = retry;
        }
        return result;
    }

    classPath(type) {
        const typeId = clean(type) || "home";
        for (const item of CLASSES) {
            if (item.type_id === typeId) return item.path;
        }
        return "/dramas";
    }

    pagePath(type, page) {
        const current = Math.max(1, parseInt(page, 10) || 1);
        const base = this.classPath(type);
        if (current === 1) return base;
        if (base.indexOf("?") >= 0) return base + "&page=" + current;
        return base + "?page=" + current;
    }

    searchPaths(keyword, page) {
        const current = Math.max(1, parseInt(page, 10) || 1);
        const q = encodeURIComponent(clean(keyword));
        const paths = [
            "/search?q=" + q,
            "/search?keyword=" + q,
            "/dramas?search=" + q,
        ];
        if (current > 1) {
            return paths.map(function (path) { return path + "&page=" + current; });
        }
        return paths;
    }

    async homeContent(filter) {
        const classes = CLASSES.map(function (item) {
            return { type_id: item.type_id, type_name: item.type_name };
        });
        return filter ? { class: classes, filters: {} } : { class: classes };
    }

    async homeVideoContent() {
        let best = [];
        try {
            for (const path of ["/", "/dramas"]) {
                const result = await this.getHtml(path);
                if (result.code < 200 || result.code >= 300) continue;
                const list = parseList(result.text, this.site);
                if (list.length > best.length) best = list;
                if (best.length >= 12) break;
            }
        } catch (error) {
            // 保持空列表，由 TVBox 展示错误。
        }
        return { list: best };
    }

    async categoryContent(type, page, filter, extend) {
        const current = Math.max(1, parseInt(page, 10) || 1);
        let result;
        try {
            result = await this.getHtml(this.pagePath(type, current));
        } catch (error) {
            result = { code: 0, text: "" };
        }
        const html = result.code >= 200 && result.code < 300 ? result.text : "";
        const list = parseList(html, this.site);
        const pagecount = html ? parsePageCount(html, current, list.length) : current;
        return {
            page: current,
            pagecount: pagecount,
            limit: PAGE_SIZE,
            total: 0,
            list: list,
        };
    }

    async searchContent(keyword, quick, page) {
        const current = Math.max(1, parseInt(page, 10) || 1);
        const key = clean(keyword);
        if (!key) return { page: current, pagecount: 1, limit: PAGE_SIZE, total: 0, list: [] };
        let html = "";
        let list = [];
        for (const path of this.searchPaths(key, current)) {
            let result;
            try {
                result = await this.getHtml(path);
            } catch (error) {
                continue;
            }
            if (result.code < 200 || result.code >= 300 || !result.text) continue;
            const currentList = parseList(result.text, this.site);
            if (currentList.length) {
                html = result.text;
                list = currentList;
                break;
            }
        }
        const pagecount = html ? parsePageCount(html, current, list.length) : current;
        return {
            page: current,
            pagecount: pagecount,
            limit: PAGE_SIZE,
            total: 0,
            list: list,
        };
    }

    async detailContent(ids) {
        const raw = clean(Array.isArray(ids) ? ids[0] : ids);
        let path = toPath(raw);
        if (!/^\/drama\//i.test(path)) {
            if (/^[A-Za-z0-9-]+$/.test(raw)) path = "/drama/" + raw;
            else return { list: [], msg: "缺少剧集地址" };
        }
        path = path.replace(/\/+$/, "");
        let result;
        try {
            result = await this.getHtml(path);
        } catch (error) {
            result = { code: 0, text: "" };
        }
        if (result.code < 200 || result.code >= 300) {
            return { list: [], msg: "详情页请求失败（HTTP " + result.code + "）" };
        }
        const html = result.text;
        const meta = parseDetailMeta(html, this.site);
        const episodes = collectEpisodes(html, this.site, path);
        const parts = [];
        for (const episode of episodes) {
            parts.push(episode.label + "$" + episode.url);
        }
        if (!parts.length) {
            parts.push("正片$" + this.site + path + "/watch");
        }
        const content = [];
        if (meta.desc) content.push(meta.desc);
        const provider = /\/providers\/([^/]+)/i.exec(html);
        if (provider) content.push("来源：" + provider[1]);
        const episodesCount = episodes.length ? episodes.length + " 集" : "";
        return {
            list: [{
                vod_id: path,
                vod_name: meta.title || path.split("/").pop(),
                vod_pic: meta.image || "",
                vod_year: meta.year || "",
                vod_content: content.join("；"),
                vod_remarks: episodesCount || (episodes.length ? episodes.length + " 集" : ""),
                vod_play_from: "AIDrama",
                vod_play_url: parts.join("#"),
            }],
        };
    }

    async playerContent(flag, id) {
        let url = clean(decodeEntities(id));
        if (!/^https?:\/\//i.test(url)) {
            if (url.startsWith("/")) url = this.site + url;
            else if (/^[A-Za-z0-9-]+$/.test(url)) url = this.site + "/drama/" + url + "/watch";
        }
        if (!/^https?:\/\//i.test(url)) return { parse: 0, jx: 0, url: "", msg: "无效播放地址" };
        if (/\.(m3u8|mp4)(?:\?|$)/i.test(url)) {
            return {
                parse: 0,
                jx: 0,
                url: url,
                header: { "User-Agent": UA, "Referer": this.site + "/" },
            };
        }
        try {
            const result = await this.getText(url, this.site, this.site + "/");
            if (result.code >= 200 && result.code < 300) {
                const parsed = parseSources(result.text);
                if (parsed.direct.length) {
                    return {
                        parse: 0,
                        jx: 0,
                        url: parsed.direct[0],
                        header: { "User-Agent": UA, "Referer": url },
                    };
                }
                if (parsed.embeds.length) {
                    return {
                        parse: 1,
                        jx: 1,
                        url: parsed.embeds[0],
                        header: { "User-Agent": UA, "Referer": url },
                    };
                }
            }
        } catch (error) {
            // 失败时交给 TVBox 的解析器或 WebView。
        }
        return {
            parse: 1,
            jx: 1,
            url: url,
            header: { "User-Agent": UA, "Referer": this.site + "/" },
        };
    }
}

export default class AIDramaSpider extends AIDrama {}
