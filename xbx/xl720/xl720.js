// FongMi / OK影视 / 影视仓 QuickJS Spider
// 目标站点：https://www.xl720.com/
// 站点是 WordPress 电影下载站，页面只提供 jianpian:// 与 ftp:// 播放地址，
// 以及 magnet: 下载地址；没有 m3u8/mp4 在线播放页。本爬虫解析公开页面，
// 将 jianpian://...path=ftp://... 中的 ftp 地址同时转换为 http 地址供播放器尝试。
// 不绕过登录、付费或版权保护。

import { Spider, htmlQuery } from "catvod";

const DEFAULT_SITE = "https://www.xl720.com";
const FALLBACK_SITE = "https://m.xl720.com";
const REQUEST_TIMEOUT = 15000;
const UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";
const PAGE_SIZE = 30;

const CLASSES = [
    { type_id: "home", type_name: "首页" },
    { type_id: "new", type_name: "最新更新" },
    { type_id: "top", type_name: "排行榜" },
    { type_id: "dongzuopian", type_name: "动作片" },
    { type_id: "fanzuipian", type_name: "犯罪片" },
    { type_id: "kehuanpian", type_name: "科幻片" },
    { type_id: "xijupian", type_name: "喜剧片" },
    { type_id: "aiqingpian", type_name: "爱情片" },
    { type_id: "xuanyipian", type_name: "悬疑片" },
    { type_id: "kongbupian", type_name: "恐怖片" },
    { type_id: "zainanpian", type_name: "灾难片" },
    { type_id: "zhanzhengpian", type_name: "战争片" },
    { type_id: "donghuapian", type_name: "动画片" },
    { type_id: "maoxian", type_name: "冒险片" },
    { type_id: "jingsong", type_name: "惊悚片" },
    { type_id: "qihuan", type_name: "奇幻片" },
    { type_id: "juqingpian", type_name: "剧情片" },
    { type_id: "jilupian", type_name: "纪录片" },
    { type_id: "daluju", type_name: "大陆电视剧" },
    { type_id: "gangtaiju", type_name: "港台电视剧" },
    { type_id: "rihanju", type_name: "日韩电视剧" },
    { type_id: "oumeiju", type_name: "欧美电视剧" },
    { type_id: "lianzaidongman", type_name: "连载动漫" },
];

const CATEGORY_SLUGS = {
    dongzuopian: "dongzuopian",
    fanzuipian: "fanzuipian",
    kehuanpian: "kehuanpian",
    xijupian: "xijupian",
    aiqingpian: "aiqingpian",
    xuanyipian: "xuanyipian",
    kongbupian: "kongbupian",
    zainanpian: "zainanpian",
    zhanzhengpian: "zhanzhengpian",
    donghuapian: "donghuapian",
    maoxian: "maoxian",
    jingsong: "jingsong",
    qihuan: "qihuan",
    juqingpian: "juqingpian",
    jilupian: "jilupian",
    daluju: "daluju",
    gangtaiju: "gangtaiju",
    rihanju: "rihanju",
    oumeiju: "oumeiju",
    lianzaidongman: "lianzaidongman",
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

function normalizeTitle(value) {
    return clean(decodeEntities(value)).replace(/\s*迅雷下载\s*$/i, "");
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

function parseList(html, site, wide) {
    const build = function (selector) {
        return htmlQuery(html, {
            queries: {
                cards: {
                    selector: selector,
                    maxRows: 600,
                    fields: {
                        href: { attribute: "href" },
                        title: { attribute: "title" },
                        text: {},
                        pic: { selector: "img", attribute: "src" },
                        pic2: { selector: "img", attribute: "data-original" },
                        alt: { selector: "img", attribute: "alt" },
                    },
                },
            },
        });
    };

    let result = build(wide ? "a[href*='/thunder/']" : "#content a[href*='/thunder/']");
    let rows = Array.isArray(result.cards) ? result.cards : [];
    if (!rows.length && !wide) {
        result = build("a[href*='/thunder/']");
        rows = Array.isArray(result.cards) ? result.cards : [];
    }

    const byId = {};
    const order = [];
    for (const row of rows) {
        const path = toPath(row.href);
        const match = /^\/thunder\/(\d+)\.html$/i.exec(path);
        if (!match) continue;
        const id = match[1];
        const rawTitle = clean(decodeEntities(row.title)) || clean(row.alt) || clean(row.text);
        const title = normalizeTitle(rawTitle);
        const pic = absoluteUrl(row.pic, site) || absoluteUrl(row.pic2, site);
        if (!byId[id]) {
            byId[id] = { vod_id: path, vod_name: title, vod_pic: pic, vod_remarks: "" };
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

function firstFtp(href) {
    const raw = clean(decodeEntities(href));
    const match = /ftp:\/\/[^"'\s<>]+/i.exec(raw);
    return match ? match[0] : "";
}

function ftpToHttp(url) {
    const text = clean(url);
    if (!/^ftp:\/\//i.test(text)) return "";
    try {
        return encodeURI(text.replace(/^ftp:/i, "http:"));
    } catch (error) {
        return text.replace(/^ftp:/i, "http:");
    }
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

function extractDate(html) {
    const result = htmlQuery(html, {
        queries: {
            date: { selector: "meta[property='article:published_time']", maxRows: 1, fields: { content: { attribute: "content" } } },
        },
    });
    const rows = Array.isArray(result.date) ? result.date : [];
    const value = rows.length ? clean(rows[0].content) : "";
    if (!value) return "";
    const match = /^(\d{4}-\d{2}-\d{2})/.exec(value);
    return match ? match[1] : "";
}

class XL720 extends Spider {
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
            if (response.code === 404) return { code: 404, content: "" };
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
        let best = [];
        try {
            // 首页缓存会偶发返回其他搜索结果页；优先用 /new 更新列表。
            const paths = ["/new?x=" + Date.now(), "/?x=" + Date.now()];
            for (const path of paths) {
                const html = await this.fetchHtml(path);
                const list = parseList(html, this.site, true);
                if (list.length > best.length) best = list;
                if (best.length >= 20) break;
            }
            return { list: best };
        } catch (error) {
            return { list: best };
        }
    }

    categoryUrl(type, page) {
        const current = Math.max(1, parseInt(page, 10) || 1);
        const typeId = clean(type) || "home";
        if (typeId === "home") {
            // 首页缓存会偶发返回其他搜索结果页；首页改用稳定的 /new 更新列表。
            return current > 1 ? "/new/page/" + current + "/?x=" + Date.now() : "/new?x=" + Date.now();
        }
        if (typeId === "new" || typeId === "top") {
            return current > 1 ? "/" + typeId + "/page/" + current + "/" : "/" + typeId;
        }
        const slug = CATEGORY_SLUGS[typeId];
        if (!slug) return "";
        return current > 1 ? "/category/" + slug + "/page/" + current + "/" : "/category/" + slug;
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
            list: parseList(html, this.site, false),
        };
    }

    async searchContent(keyword, quick, page) {
        const current = Math.max(1, parseInt(page, 10) || 1);
        const key = clean(keyword);
        if (!key) return { page: current, pagecount: 1, limit: PAGE_SIZE, total: 0, list: [] };

        // WordPress REST 搜索不受站点搜索结果页缓存影响，优先使用。
        const apiPath = "/wp-json/wp/v2/posts?search=" + encodeURIComponent(key)
            + "&per_page=" + PAGE_SIZE + "&page=" + current
            + "&_fields=id,link,title,content,date";
        try {
            const result = await this.request(apiPath, this.site + "/");
            const text = clean(result.content);
            if (text && text.charAt(0) === "[") {
                const rows = JSON.parse(text);
                if (Array.isArray(rows)) {
                    const list = [];
                    for (const row of rows) {
                        const path = toPath(row && row.link);
                        if (!/^\/thunder\/\d+\.html$/i.test(path)) continue;
                        const titleObj = row && row.title ? row.title : {};
                        const title = normalizeTitle(clean(decodeEntities(titleObj.rendered)));
                        const content = row && row.content ? String(row.content.rendered || "") : "";
                        const picMatch = /<img[^>]+src=["']([^"']+)["']/i.exec(content);
                        const dateMatch = /^(\d{4}-\d{2}-\d{2})/.exec(clean(row && row.date));
                        list.push({
                            vod_id: path,
                            vod_name: title,
                            vod_pic: picMatch ? absoluteUrl(picMatch[1], this.site) : "",
                            vod_remarks: dateMatch ? dateMatch[1] : "",
                        });
                    }
                    let pagecount = 1;
                    const headers = result.headers || {};
                    const rawTotal = headers["x-wp-totalpages"] || headers["X-WP-TotalPages"] || "";
                    if (rawTotal) {
                        const parsed = parseInt(String(rawTotal), 10);
                        if (Number.isFinite(parsed) && parsed > pagecount) pagecount = parsed;
                    }
                    return { page: current, pagecount: pagecount, limit: PAGE_SIZE, total: list.length, list: list };
                }
            }
        } catch (error) {
            // REST 搜索失败时回退到 HTML 搜索结果页。
        }

        const path = current > 1 ? "/page/" + current + "/?s=" + encodeURIComponent(key) : "/?s=" + encodeURIComponent(key);
        const html = await this.fetchHtml(path);
        return {
            page: current,
            pagecount: parsePageCount(html),
            limit: PAGE_SIZE,
            total: 0,
            list: parseList(html, this.site, false),
        };
    }

    async detailContent(ids) {
        const raw = clean(Array.isArray(ids) ? ids[0] : ids);
        const path = toPath(raw) || raw;
        if (!/^\/thunder\/\d+\.html$/i.test(path)) return { list: [], msg: "缺少详情路径" };
        const detailUrl = this.site + path;
        try {
            const html = await this.fetchHtml(path, detailUrl);
            if (!html) return { list: [], msg: "详情页无内容" };

            const result = htmlQuery(html, {
                queries: {
                    title: { selector: "h1.postli-1", maxRows: 1, fields: { text: {} } },
                    title2: { selector: "meta[property='og:title']", maxRows: 1, fields: { content: { attribute: "content" } } },
                    pic: { selector: "#mainpic img", maxRows: 1, fields: { src: { attribute: "src" } } },
                    pic2: { selector: "meta[property='og:image']", maxRows: 1, fields: { content: { attribute: "content" } } },
                    desc: { selector: "meta[name='description']", maxRows: 1, fields: { content: { attribute: "content" } } },
                    plays: { selector: "#play_list a.play-link", maxRows: 30, fields: { href: { attribute: "href" }, text: {}, title: { attribute: "title" } } },
                    magnets: { selector: "#zdownload a[href^='magnet:']", maxRows: 30, fields: { href: { attribute: "href" } } },
                },
            });

            const titleRow = (Array.isArray(result.title) && result.title[0]) || {};
            const title2Row = (Array.isArray(result.title2) && result.title2[0]) || {};
            const picRow = (Array.isArray(result.pic) && result.pic[0]) || {};
            const pic2Row = (Array.isArray(result.pic2) && result.pic2[0]) || {};
            const descRow = (Array.isArray(result.desc) && result.desc[0]) || {};

            const title = normalTitle(clean(decodeEntities(titleRow.text)) || clean(decodeEntities(title2Row.content)));
            const pic = absoluteUrl(picRow.src, this.site) || absoluteUrl(pic2Row.content, this.site);
            let desc = clean(decodeEntities(descRow.content));

            const playLinks = [];
            const seen = new Set();
            const rows = Array.isArray(result.plays) ? result.plays : [];
            for (const row of rows) {
                const label = clean(decodeEntities(row.text)) || clean(row.title) || ("线路" + (playLinks.length + 1));
                const href = clean(decodeEntities(row.href));
                const ftp = firstFtp(href);
                let url = "";
                if (ftp) {
                    url = ftp;
                } else if (/^https?:\/\//i.test(href) || /^magnet:/i.test(href)) {
                    url = href;
                }
                if (!url || seen.has(url)) continue;
                seen.add(url);
                playLinks.push({ label: label, url: url });
            }

            const magnetRows = Array.isArray(result.magnets) ? result.magnets : [];
            const magnets = [];
            const magnetSeen = new Set();
            for (const row of magnetRows) {
                const href = clean(decodeEntities(row.href));
                if (!/^magnet:/i.test(href) || magnetSeen.has(href)) continue;
                magnetSeen.add(href);
                magnets.push(href);
            }
            if (magnets.length) {
                desc = (desc ? desc + "\n\n" : "") + "磁力链接（需迅雷等下载工具）：\n" + magnets.join("\n");
            }

            if (!playLinks.length) {
                return {
                    list: [{
                        vod_id: path,
                        vod_name: title || "未知影片",
                        vod_pic: pic,
                        vod_content: desc,
                        vod_play_from: "",
                        vod_play_url: "",
                    }],
                    msg: "该页没有可用的在线播放链接，只有磁力/迅雷下载",
                };
            }

            const urls = [];
            for (const item of playLinks) {
                if (/^ftp:/i.test(item.url)) {
                    const httpUrl = ftpToHttp(item.url);
                    urls.push(item.label + "$" + item.url);
                    if (httpUrl && httpUrl !== item.url) urls.push(item.label + " HTTP$" + httpUrl);
                } else {
                    urls.push(item.label + "$" + item.url);
                }
            }

            return {
                list: [{
                    vod_id: path,
                    vod_name: title || "未知影片",
                    vod_pic: pic,
                    vod_content: desc,
                    vod_play_from: "XL720",
                    vod_play_url: urls.join("#"),
                }],
            };
        } catch (error) {
            return { list: [], msg: "详情解析失败：" + String(error) };
        }
    }

    playerContent(flag, id, vipFlags) {
        const url = clean(decodeEntities(id));
        if (/^https?:\/\//i.test(url)) {
            return {
                parse: 0,
                jx: 0,
                url: url,
                header: { "User-Agent": UA, "Referer": this.site + "/" },
            };
        }
        if (/^ftp:\/\//i.test(url)) {
            return {
                parse: 0,
                jx: 0,
                url: url,
                header: { "User-Agent": UA, "Referer": this.site + "/" },
            };
        }
        if (/^magnet:/i.test(url)) {
            return { parse: 0, jx: 0, url: "", msg: "磁力链接需要下载工具，TVBox 不能直接播放" };
        }
        return { parse: 0, jx: 0, url: "", msg: "无效播放地址" };
    }
}

function normalTitle(value) {
    return normalizeTitle(value);
}

export default class XL720Spider extends XL720 {}
