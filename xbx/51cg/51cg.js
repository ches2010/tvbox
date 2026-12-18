// FongMi / OK影视 / 影视仓 QuickJS Spider
// 目标站点：https://51cg1.com/
// 站点为 Mirages 主题的 HTML 内容站：列表/分类/搜索/详情均为服务端页面。
// 播放地址为 /hls/<id>/index.m3u8，需要先调用 /api/sign?k=hls:<id> 取得 e/s 参数。
// 本文件只解析站点公开页面，不绕过登录、付费或版权保护。

import { Spider, htmlQuery } from "catvod";

const DEFAULT_SITE = "https://51cg1.com";
const FALLBACK_SITE = "https://51cg1.mom";
const REQUEST_TIMEOUT = 15000;
const UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";
const PAGE_SIZE = 25;

const CLASSES = [
    { type_id: "home", type_name: "首页" },
    { type_id: "wpcz", type_name: "今日吃瓜" },
    { type_id: "rdsj", type_name: "热门大瓜" },
    { type_id: "mrds", type_name: "每日大赛" },
    { type_id: "whhj", type_name: "网黄合集" },
    { type_id: "whhl", type_name: "网红黑料" },
    { type_id: "whmx", type_name: "明星黑料" },
    { type_id: "gcjq", type_name: "国产剧情" },
    { type_id: "thjx", type_name: "探花精选" },
    { type_id: "mrdg", type_name: "吃瓜榜单" },
    { type_id: "yczq", type_name: "原创博主" },
    { type_id: "xsxy", type_name: "学生校园" },
    { type_id: "cbdj", type_name: "AI成人短剧" },
];

const CATEGORY_SLUGS = {
    wpcz: "wpcz",
    rdsj: "rdsj",
    mrds: "mrds",
    whhj: "whhj",
    whhl: "whhl",
    whmx: "whmx",
    gcjq: "gcjq",
    thjx: "thjx",
    mrdg: "mrdg",
    yczq: "yczq",
    xsxy: "xsxy",
    cbdj: "cbdj",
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

function dateFromInfo(info) {
    const text = clean(info);
    const match = /(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日/.exec(text);
    if (!match) return "";
    const month = match[2].length < 2 ? "0" + match[2] : match[2];
    const day = match[3].length < 2 ? "0" + match[3] : match[3];
    return match[1] + "-" + month + "-" + day;
}

function normalizeDate(value) {
    const text = clean(value);
    if (!text) return "";
    const match = /^(\d{4}-\d{2}-\d{2})/.exec(text);
    return match ? match[1] : "";
}

function parsePageCount(html) {
    const result = htmlQuery(html, {
        queries: {
            pager: {
                selector: ".page-navigator a",
                maxRows: 300,
                fields: { href: { attribute: "href" }, text: {} },
            },
            maxPage: {
                selector: "input#pageNum",
                maxRows: 1,
                fields: { max: { attribute: "max" } },
            },
        },
    });

    let max = 0;
    const rows = Array.isArray(result.pager) ? result.pager : [];
    for (const row of rows) {
        const text = clean(row.text);
        if (/^\d+$/.test(text)) {
            const value = parseInt(text, 10);
            if (Number.isFinite(value) && value > max) max = value;
        }
        const href = String(row.href || "");
        const match = /\/(\d+)\/?$/.exec(href);
        if (match) {
            const value = parseInt(match[1], 10);
            if (Number.isFinite(value) && value > max) max = value;
        }
    }
    const maxRows = Array.isArray(result.maxPage) ? result.maxPage : [];
    if (maxRows.length) {
        const value = parseInt(clean(maxRows[0].max), 10);
        if (Number.isFinite(value) && value > max) max = value;
    }
    return max > 0 ? max : 1;
}

function parseList(html, site) {
    const result = htmlQuery(html, {
        queries: {
            cards: {
                selector: "article",
                maxRows: 120,
                fields: {
                    href: { selector: "a", attribute: "href" },
                    title: { selector: ".post-card-title" },
                    pic: { selector: ".blog-background", attribute: "data-enc" },
                    picBg: { selector: ".blog-background", attribute: "x-bg-loader-url" },
                    picBg2: { selector: ".blog-background", attribute: "z-bg-loader-url" },
                    date: { selector: "meta[itemprop=datePublished]", attribute: "content" },
                    info: { selector: ".post-card-info" },
                },
            },
        },
    });

    const rows = Array.isArray(result.cards) ? result.cards : [];
    const output = [];
    const seen = new Set();
    for (const row of rows) {
        const path = toPath(row.href);
        if (!/^\/archives\/\d+\/?$/i.test(path) || seen.has(path)) continue;
        const title = clean(decodeEntities(row.title));
        if (!title) continue;
        const pic = absoluteUrl(row.pic || row.picBg || row.picBg2, site);
        const date = normalizeDate(row.date) || dateFromInfo(row.info);
        seen.add(path);
        output.push({
            vod_id: path,
            vod_name: title,
            vod_pic: pic,
            vod_remarks: date,
        });
    }
    return output;
}

class C51 extends Spider {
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
        const candidates = [this.activeSite].concat(this.sites.filter((item) => item !== this.activeSite));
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
            if (response.code === 404) return { code: 404, content: "" };
            if (response.code < 200 || response.code >= 300) {
                lastError = "HTTP " + response.code;
                continue;
            }
            this.activeSite = site;
            this.site = site;
            return { code: response.code, content: String(response.content == null ? "" : response.content) };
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
        const typeId = clean(type) || "home";
        if (typeId === "home") {
            return current > 1 ? "/page/" + current + "/" : "/";
        }
        const slug = CATEGORY_SLUGS[typeId];
        if (!slug) return "";
        return current > 1 ? "/category/" + slug + "/" + current + "/" : "/category/" + slug + "/";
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
        const base = "/search/" + encodeURIComponent(key) + "/";
        const path = current > 1 ? base + current + "/" : base;
        const html = await this.fetchHtml(path);
        return {
            page: current,
            pagecount: parsePageCount(html),
            limit: PAGE_SIZE,
            total: 0,
            list: parseList(html, this.site),
        };
    }

    async signing(id, referer) {
        const path = "/api/sign?k=" + encodeURIComponent("hls:" + id);
        try {
            const result = await this.request(path, referer);
            const data = JSON.parse(result.content || "{}");
            if (data && data.s != null && data.e != null) {
                return { e: String(data.e), s: String(data.s) };
            }
        } catch (error) {
            // 签名失败时回退到未签名地址，由播放器/站点决定是否仍可播放。
        }
        return null;
    }

    appendSign(url, sign) {
        if (!sign) return url;
        const separator = url.indexOf("?") >= 0 ? "&" : "?";
        return url + separator + "e=" + encodeURIComponent(sign.e) + "&s=" + encodeURIComponent(sign.s);
    }

    async detailContent(ids) {
        const raw = clean(Array.isArray(ids) ? ids[0] : ids);
        const path = toPath(raw) || raw;
        if (!typeIdPath(path)) return { list: [], msg: "缺少详情路径" };
        const detailUrl = this.site + path;
        try {
            const html = await this.fetchHtml(path, detailUrl);
            if (!html) return { list: [], msg: "详情页无内容" };

            const result = htmlQuery(html, {
                queries: {
                    title: { selector: "h1.post-title", maxRows: 1, fields: { text: {} } },
                    players: { selector: "div.dplayer[data-config]", maxRows: 16, fields: { config: { attribute: "data-config" } } },
                    video: { selector: "video#player", maxRows: 1, fields: { src: { attribute: "data-src" }, poster: { attribute: "data-enc" } } },
                    desc: { selector: "meta[name=description]", maxRows: 1, fields: { content: { attribute: "content" } } },
                    date: { selector: "meta[itemprop=datePublished]", maxRows: 1, fields: { content: { attribute: "content" } } },
                },
            });

            const titleRow = (Array.isArray(result.title) && result.title[0]) || {};
            const videoRow = (Array.isArray(result.video) && result.video[0]) || {};
            const descRow = (Array.isArray(result.desc) && result.desc[0]) || {};
            const dateRow = (Array.isArray(result.date) && result.date[0]) || {};

            const title = clean(decodeEntities(titleRow.text));

            const urls = [];
            const players = Array.isArray(result.players) ? result.players : [];
            for (const row of players) {
                const rawUrl = parsePlayerConfig(String((row && row.config) || ""));
                if (!rawUrl) continue;
                const full = absoluteUrl(rawUrl, this.site);
                if (full && urls.indexOf(full) < 0) urls.push(full);
            }
            // 兼容旧结构：<video id="player" data-src>
            const rawHls = clean(decodeEntities(videoRow.src));
            if (!urls.length && rawHls) {
                const legacy = absoluteUrl(rawHls, this.site);
                if (legacy) urls.push(legacy);
            }
            if (!title) return { list: [], msg: "详情页缺少标题" };
            if (!urls.length) return { list: [], msg: "该内容没有视频播放地址（可能是文章）" };

            const parts = [];
            for (let i = 0; i < urls.length; i++) {
                let playUrl = urls[i];
                const idMatch = /\/hls\/(\d+)\//.exec(playUrl);
                if (idMatch && playUrl.indexOf("auth_key=") < 0) {
                    const sign = await this.signing(idMatch[1], detailUrl);
                    playUrl = this.appendSign(playUrl, sign);
                }
                parts.push((urls.length > 1 ? "正片" + (i + 1) : "正片") + "$" + playUrl);
            }
            const poster = absoluteUrl(videoRow.poster, this.site) || fallbackPoster(html);
            const date = normalizeDate(dateRow.content);
            const desc = clean(decodeEntities(descRow.content)).slice(0, 600);

            return {
                list: [{
                    vod_id: path,
                    vod_name: title,
                    vod_pic: poster,
                    vod_year: date ? date.slice(0, 4) : "",
                    vod_area: "国产",
                    vod_actor: "51吃瓜网",
                    vod_content: desc || title,
                    vod_remarks: date,
                    type_name: "51CG",
                    vod_play_from: "51CG",
                    vod_play_url: parts.join("#"),
                }],
            };
        } catch (error) {
            return { list: [], msg: String(error) };
        }
    }

    playerContent(flag, id) {
        const raw = clean(id);
        const url = /^https?:\/\//i.test(raw) ? raw : "";
        if (!url) return { parse: 0, jx: 0, msg: "无效播放地址" };
        return {
            parse: 0,
            jx: 0,
            url: url,
            header: {
                "User-Agent": UA,
                "Referer": this.site + "/",
            },
        };
    }
}

function parsePlayerConfig(text) {
    if (!text) return "";
    try {
        const data = JSON.parse(text);
        const video = data && data.video;
        let url = video && typeof video === "object" ? video.url : "";
        if (!url && data && data.video_h265 && data.video_h265.url) url = data.video_h265.url;
        return typeof url === "string" ? url.trim() : "";
    } catch (error) {
        return "";
    }
}

function fallbackPoster(html) {
    const og = /property="og:image" content="([^"]+)"/i.exec(html);
    if (og && og[1] && og[1].indexOf("social-default") < 0) return og[1];
    const img = /https?:\/\/pic\.[^"'\s<>]+\.(?:jpe?g|png|webp|gif)/i.exec(html);
    return img ? img[0] : "";
}

function typeIdPath(path) {
    return /^\/archives\/\d+\/?$/i.test(String(path || ""));
}

export default C51;
