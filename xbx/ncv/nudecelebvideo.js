// FongMi / OK影视 / 影视仓 QuickJS Spider
// 目标站点：https://nudecelebvideo.net/
// 站点为 DLE（DataLife Engine）：列表/搜索是 HTML，详情页通过 Keep2Share 的预览接口取 MP4。
// 该项目只解析站点公开页面，不破解付费下载；Keep2Share 对访客通常只提供预览流。

import { Spider, htmlQuery } from "catvod";

const DEFAULT_SITE = "https://nudecelebvideo.net";
const PAGE_SIZE = 21;
const REQUEST_TIMEOUT = 30000;
const UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";

// 首页和分类页的 21 条/页；搜索页由 DLE 按 21 条分页。
const CLASSES = [
    { type_id: "new", type_name: "最新" },
    { type_id: "hd", type_name: "高清" },
    { type_id: "movie", type_name: "电影裸戏" },
    { type_id: "sex", type_name: "性爱" },
    { type_id: "topless", type_name: "上身全裸" },
    { type_id: "full", type_name: "正面全裸" },
    { type_id: "lesbian", type_name: "女同" },
    { type_id: "explicit", type_name: "暴露" },
    { type_id: "clips", type_name: "片段" },
    { type_id: "tv", type_name: "电视裸戏" },
    { type_id: "bush", type_name: "BUSH" },
    { type_id: "butt", type_name: "BUTT" },
];

const CATEGORY_PATHS = {
    hd: "/hd-video-celebrities/",
    movie: "/movie-nudity-celebrities/",
    sex: "/sex-celebrities/",
    topless: "/topless-celebrities/",
    full: "/full-frontal-celebrities/",
    lesbian: "/lesbian-celebrities/",
    explicit: "/explicit-celebrities/",
    clips: "/clips-celebrities/",
    tv: "/tv-nudity-celebrities/",
    bush: "/bush-celebrities/",
    butt: "/butt-celebrities/",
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

function absoluteUrl(value, site) {
    const url = clean(value);
    if (!url || /^data:/i.test(url)) return "";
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

function isPostPath(path) {
    return /\.html(?:[?#].*)?$/i.test(String(path || ""));
}

function nameFromPath(path) {
    const part = String(path || "").split("/").pop() || "";
    let name = part.replace(/\.html(?:[?#].*)?$/i, "");
    name = name.replace(/^\d+-/, "");
    try {
        return decodeURIComponent(name).replace(/[-_]+/g, " ");
    } catch (error) {
        return name.replace(/[-_]+/g, " ");
    }
}

function parsePageCount(html) {
    const totalMatch = /Found\s+(\d+)\s+responses/i.exec(html);
    if (totalMatch) {
        const total = parseInt(totalMatch[1], 10);
        if (Number.isFinite(total) && total > 0) return Math.ceil(total / PAGE_SIZE);
    }

    const result = htmlQuery(html, {
        queries: {
            pager: {
                selector: "div.navigation a, .pagination a, div.pagi-nav a",
                maxRows: 400,
                fields: { href: { attribute: "href" }, text: {} },
            },
            pages: {
                selector: "a",
                maxRows: 2500,
                fields: { href: { attribute: "href" }, text: {} },
            },
        },
    });

    let max = 0;
    const inspect = function (rows) {
        if (!Array.isArray(rows)) return;
        for (const row of rows) {
            const text = clean(row.text);
            if (/^\d+$/.test(text)) {
                const value = parseInt(text, 10);
                if (Number.isFinite(value) && value > max) max = value;
            }
            const href = String(row.href || "");
            const match = /\/page\/(\d+)\//i.exec(href);
            if (match) {
                const value = parseInt(match[1], 10);
                if (Number.isFinite(value) && value > max) max = value;
            }
        }
    };
    inspect(result.pager);
    if (max > 0) return max;
    inspect(result.pages);
    return max > 0 ? max : 1;
}

function parseList(html, site) {
    const fields = {
        href: { selector: "a", attribute: "href" },
        title: { selector: "h2.th-title" },
        titleAlt: { selector: "img", attribute: "alt" },
        pic: { selector: "img", attribute: "data-src" },
        picSrc: { selector: "img", attribute: "src" },
        duration: { selector: ".th-time" },
        views: { selector: ".th-views" },
        category: { selector: ".th-cat" },
    };
    const result = htmlQuery(html, {
        queries: {
            main: { selector: "div.th-item-1", maxRows: 300, fields: fields },
            fallback: { selector: "div.th-item", maxRows: 300, fields: fields },
        },
    });

    let rows = Array.isArray(result.main) ? result.main : [];
    if (!rows.length) rows = Array.isArray(result.fallback) ? result.fallback : [];
    const output = [];
    const seen = new Set();
    for (const row of rows) {
        const path = toPath(row.href);
        if (!isPostPath(path) || seen.has(path)) continue;

        let name = clean(decodeEntities(row.title));
        if (!name) name = clean(decodeEntities(row.titleAlt));
        if (!name) name = nameFromPath(path);
        if (!name) continue;

        const pic = clean(row.pic) || clean(row.picSrc);
        const duration = clean(decodeEntities(row.duration));
        const remarks = duration;

        seen.add(path);
        output.push({
            vod_id: path,
            vod_name: name,
            vod_pic: absoluteUrl(pic, site),
            vod_remarks: remarks,
        });
    }
    return output;
}

function k2sIdFromHtml(html) {
    const match = /(?:k2s\.cc|keep2share\.cc|keep2s\.cc)\/file\/([0-9A-Za-z_-]+)/i.exec(html);
    if (match) return match[1];
    const any = /\/file\/([0-9A-Za-z_-]{8,})\//.exec(html);
    return any ? any[1] : "";
}

function previewSources(fileData) {
    const preview = fileData && fileData.videoPreview ? fileData.videoPreview : null;
    if (!preview || preview.disabled) return [];
    const sources = [];
    const main = clean(preview.video);
    if (main) {
        let label = "预览";
        const height = fileData.videoInfo && fileData.videoInfo.resolution ? parseInt(fileData.videoInfo.resolution.height, 10) : 0;
        if (height >= 2160) label = "4K预览";
        else if (height >= 1080) label = "1080P预览";
        else if (height >= 720) label = "720P预览";
        sources.push({ label: label, url: main });
    }
    const alternatives = Array.isArray(preview.alternativeResolutions) ? preview.alternativeResolutions : [];
    for (const item of alternatives) {
        const url = clean(item && item.url);
        if (!url) continue;
        const label = clean(item.resolution) ? String(item.resolution).toUpperCase() + "预览" : "备用预览";
        sources.push({ label: label, url: url });
    }
    const unique = [];
    const seen = new Set();
    for (const item of sources) {
        if (!item.url || seen.has(item.url)) continue;
        seen.add(item.url);
        unique.push(item);
    }
    return unique;
}

export default class NudeCelebVideo extends Spider {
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

    headers(referer) {
        return {
            "User-Agent": this.ua,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8,ru;q=0.7",
            "Referer": referer || (this.site + "/"),
        };
    }

    async fetch(url, referer) {
        const response = await this.net.req(url, {
            headers: this.headers(referer),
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
        try {
            const html = await this.fetch(this.site + "/");
            return { list: parseList(html, this.site) };
        } catch (error) {
            return { list: [] };
        }
    }

    categoryUrl(type, page) {
        const p = Math.max(1, parseInt(page, 10) || 1);
        if (type === "new") {
            return p > 1 ? this.site + "/page/" + p + "/" : this.site + "/";
        }
        const path = CATEGORY_PATHS[type];
        if (!path) return "";
        return this.site + path + (p > 1 ? "page/" + p + "/" : "");
    }

    async categoryContent(tid, pg) {
        const typeId = String(tid == null ? "" : tid);
        const page = Math.max(1, parseInt(pg, 10) || 1);
        const url = this.categoryUrl(typeId, page);
        if (!url) return { list: [], page: page, pagecount: 1, limit: PAGE_SIZE };
        try {
            const html = await this.fetch(url);
            return {
                list: parseList(html, this.site),
                page: page,
                pagecount: parsePageCount(html),
                limit: PAGE_SIZE,
            };
        } catch (error) {
            return { list: [], page: page, pagecount: 1, limit: PAGE_SIZE };
        }
    }

    searchUrl(keyword, page) {
        const p = Math.max(1, parseInt(page, 10) || 1);
        let url = this.site + "/index.php?do=search&subaction=search&story=" + encodeURIComponent(keyword);
        if (p > 1) url += "&search_start=" + p;
        return url;
    }

    async searchContent(key, quick, pg) {
        const keyword = clean(key);
        if (!keyword) return { list: [], page: 1, pagecount: 1, limit: PAGE_SIZE };
        const page = Math.max(1, parseInt(pg, 10) || 1);
        try {
            const html = await this.fetch(this.searchUrl(keyword, page));
            return {
                list: parseList(html, this.site),
                page: page,
                pagecount: parsePageCount(html),
                limit: PAGE_SIZE,
            };
        } catch (error) {
            return { list: [], page: page, pagecount: 1, limit: PAGE_SIZE };
        }
    }

    async resolveK2s(fileId) {
        const api = "https://api.k2s.cc/v1/files/" + encodeURIComponent(fileId)
            + "?referer=" + encodeURIComponent(this.site + "/")
            + "&embed=permanentAbuse";
        const response = await this.net.req(api, {
            headers: {
                "User-Agent": this.ua,
                "Accept": "application/json",
                "Referer": this.site + "/",
            },
            timeout: REQUEST_TIMEOUT,
            callTimeout: REQUEST_TIMEOUT + 15000,
        });
        if (response.error || response.code < 200 || response.code >= 300) return null;
        let data;
        try {
            data = JSON.parse(String(response.content || "{}"));
        } catch (error) {
            return null;
        }
        return previewSources(data);
    }

    async detailContent(ids) {
        const values = Array.isArray(ids) ? ids : [ids];
        const list = [];
        for (const value of values) {
            const path = toPath(value);
            if (!path || !isPostPath(path)) continue;
            const detailUrl = this.site + path;
            try {
                const html = await this.fetch(detailUrl);
                if (!html) continue;

                const result = htmlQuery(html, {
                    queries: {
                        title: { selector: "div.ftwo h1, h1", maxRows: 1, fields: { text: {} } },
                        ogTitle: { selector: 'meta[property="og:title"]', maxRows: 1, fields: { content: { attribute: "content" } } },
                        description: { selector: 'meta[property="og:description"]', maxRows: 1, fields: { content: { attribute: "content" } } },
                        keywords: { selector: 'meta[name="news_keywords"]', maxRows: 1, fields: { content: { attribute: "content" } } },
                        screenshot: { selector: "#screens img, .xfieldimagegallery img", maxRows: 1, fields: { src: { attribute: "data-src" }, src2: { attribute: "src" } } },
                    },
                });

                const titleRow = Array.isArray(result.title) && result.title.length ? result.title[0] : null;
                const ogTitle = Array.isArray(result.ogTitle) && result.ogTitle.length ? result.ogTitle[0] : null;
                const title = clean(decodeEntities((titleRow && titleRow.text) || (ogTitle && ogTitle.content))) || nameFromPath(path);
                if (!title) continue;

                const fileId = k2sIdFromHtml(html);
                const sources = fileId ? await this.resolveK2s(fileId) : [];
                if (!sources.length) continue;

                const shot = Array.isArray(result.screenshot) && result.screenshot.length ? result.screenshot[0] : null;
                const poster = absoluteUrl((shot && (shot.src || shot.src2)) || "", this.site);
                const description = clean(decodeEntities((Array.isArray(result.description) && result.description[0] && result.description[0].content) || ""));
                const keywords = clean(decodeEntities((Array.isArray(result.keywords) && result.keywords[0] && result.keywords[0].content) || ""));

                list.push({
                    vod_id: path,
                    vod_name: title,
                    vod_pic: poster,
                    vod_year: "",
                    vod_area: "",
                    vod_actor: "",
                    vod_content: description || keywords,
                    vod_remarks: "K2S 预览",
                    type_name: "NudeCelebVideo",
                    vod_play_from: "K2S预览",
                    vod_play_url: sources.map(function (item) {
                        return item.label + "$" + item.url;
                    }).join("#"),
                });
            } catch (error) {
                // 单个条目失败不影响同批其他条目。
            }
        }
        if (!list.length) return { list: [], msg: "未取得可播放的 Keep2Share 预览流" };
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
