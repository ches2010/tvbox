// FongMi / OK影视 / 影视仓 QuickJS Spider
// 目标站点：https://cqs.ydny5.buzz/cn/home/web/
// 仅实现公开页面解析；站内内容与版权归原站点所有。
import { Spider, htmlQuery } from "catvod";
const SITE = "https://cqs.ydny5.buzz";
const HOME_PATH = "/cn/home/web/";
const PAGE_SIZE = 96;
const REQUEST_TIMEOUT = 20000;
const HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9",
    // 站点 JS 挑战页要求的通行 cookie（否则返回 429 挑战页），_v 参数并非必需
    "Cookie": "_vpass=1",
};
const CATEGORIES = [
    { id: "20", name: "主播网红" },
    { id: "21", name: "偷拍自拍" },
    { id: "22", name: "人妻熟女" },
    { id: "23", name: "强奸乱伦" },
    { id: "24", name: "制服丝袜" },
    { id: "25", name: "自慰变态" },
    { id: "26", name: "国产精品" },
    { id: "27", name: "亚洲情色" },
    { id: "28", name: "卡通动漫" },
    { id: "29", name: "三级伦理" },
    { id: "30", name: "欧美精品" },
];
function clean(value) {
    return String(value == null ? "" : value).replace(/\s+/g, " ").trim();
}
function absoluteUrl(value) {
    const url = clean(value);
    if (!url || /^data:/i.test(url)) return "";
    if (/^https?:\/\//i.test(url)) return url;
    if (url.startsWith("//")) return "https:" + url;
    return SITE + (url.startsWith("/") ? url : "/" + url);
}
function videoIdFromHref(value) {
    const match = /^\/(\d+)\.html$/.exec(String(value == null ? "" : value).trim());
    return match ? match[1] : "";
}
function compareNumericIdDesc(left, right) {
    const a = String(left == null ? "" : left);
    const b = String(right == null ? "" : right);
    if (a.length !== b.length) return b.length - a.length;
    if (a === b) return 0;
    return a < b ? 1 : -1;
}
function parseItems(html) {
    const result = htmlQuery(html, {
        queries: {
            items: {
                selector: "div.item-image",
                maxRows: 1024,
                fields: {
                    href: { selector: "a.item-image-i", attribute: "href" },
                    title: { selector: "a.item-image-i", attribute: "title" },
                    alt: { selector: "a.item-image-i img", attribute: "alt" },
                    pic: { selector: "a.item-image-i img", attribute: "src" },
                    picLazy: { selector: "a.item-image-i img", attribute: "data-src" },
                    date: { selector: "a.item-image-c" },
                },
            },
        },
    });
    const rows = Array.isArray(result.items) ? result.items : [];
    const output = [];
    const seen = new Set();
    for (const row of rows) {
        const id = videoIdFromHref(row.href);
        if (!id || seen.has(id)) continue;
        const title = clean(row.title) || clean(row.alt);
        if (!title) continue;
        seen.add(id);
        let pic = clean(row.pic);
        if (!pic || /^data:/i.test(pic) || pic.indexOf("loading") >= 0) pic = clean(row.picLazy);
        if (/^data:/i.test(pic)) pic = "";
        output.push({
            vod_id: id,
            vod_name: title,
            vod_pic: absoluteUrl(pic),
            vod_remarks: clean(row.date),
        });
    }
    return output;
}
function maxPageFromHtml(html) {
    const end = /class="[^"]*wr_pageend[^"]*"[^>]*href="([^"]+)"|href="([^"]+)"[^>]*class="[^"]*wr_pageend[^"]*"/.exec(html);
    if (end) {
        const href = end[1] || end[2];
        const number = /[\/-](\d+)\.html/.exec(href);
        if (number) {
            const value = parseInt(number[1], 10);
            if (Number.isFinite(value) && value > 0) return value;
        }
    }
    const current = /class="[^"]*curwrpage[^"]*"[^>]*>\s*(\d+)\s*</.exec(html);
    if (current) {
        const value = parseInt(current[1], 10);
        if (Number.isFinite(value) && value > 0) return value;
    }
    return 1;
}
function pageCountFor(html, list, pageNo) {
    if (!list.length && pageNo <= 1) return 1;
    return maxPageFromHtml(html);
}
function parseChallengeCookies(html) {
    const cookies = [];
    const re = /document\.cookie\s*=\s*["']([^;"']+)/g;
    let match;
    while ((match = re.exec(html)) !== null) {
        const pair = clean(match[1]);
        if (pair && pair.indexOf("=") > 0 && cookies.indexOf(pair) < 0) cookies.push(pair);
    }
    return cookies;
}
function parseDetail(html, id) {
    const result = htmlQuery(html, {
        queries: {
            heading: {
                selector: "h1",
                maxRows: 1,
                fields: { text: {} },
            },
            category: {
                selector: ".item-categies a",
                maxRows: 1,
                fields: { text: {} },
            },
            meta: {
                selector: ".article-meta-i",
                maxRows: 10,
                fields: { text: {} },
            },
            play: {
                selector: "#__v3_u",
                maxRows: 1,
                fields: { text: {} },
            },
            poster: {
                selector: "#__v3_p",
                maxRows: 1,
                fields: { text: {} },
            },
            description: {
                selector: 'meta[name="description"]',
                maxRows: 1,
                fields: { content: { attribute: "content" } },
            },
        },
    });
    const heading = Array.isArray(result.heading) && result.heading.length ? result.heading[0] : null;
    const title = clean(heading && heading.text);
    if (!title) return null;
    const playRow = Array.isArray(result.play) && result.play.length ? result.play[0] : null;
    const rawPlay = clean(playRow && playRow.text);
    let playUrl = "";
    if (rawPlay) {
        const match = /https?:\/\/[^\s$#]+\.m3u8(?:\?[^\s$#]*)?/i.exec(rawPlay);
        playUrl = match ? match[0] : rawPlay;
        if (!match && playUrl.indexOf("$") >= 0) {
            const plain = /https?:\/\/[^\s$#]+/i.exec(playUrl);
            if (plain) playUrl = plain[0];
        }
    }
    if (!playUrl || !/^https?:\/\//i.test(playUrl)) return null;
    const posterRow = Array.isArray(result.poster) && result.poster.length ? result.poster[0] : null;
    const poster = absoluteUrl(posterRow && posterRow.text);
    const categoryRow = Array.isArray(result.category) && result.category.length ? result.category[0] : null;
    const category = clean(categoryRow && categoryRow.text);
    const metaRows = Array.isArray(result.meta) ? result.meta : [];
    const meta = metaRows.map((item) => clean(item.text));
    const date = meta[0] || "";
    const views = meta[2] || "";
    const yearMatch = /(20\d{2})/.exec(date);
    const descriptionRow = Array.isArray(result.description) && result.description.length ? result.description[0] : null;
    const description = clean(descriptionRow && descriptionRow.content);
    return {
        vod_id: id,
        vod_name: title,
        vod_pic: poster,
        vod_year: yearMatch ? yearMatch[1] : "",
        vod_area: "",
        vod_actor: "",
        vod_content: description,
        vod_remarks: views || date,
        type_name: category,
        vod_play_from: "线路1",
        vod_play_url: "正片$" + playUrl,
    };
}
export default class Ydny5 extends Spider {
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
        this.headers = Object.assign({}, HEADERS);
        if (this.options.ua) this.headers["User-Agent"] = String(this.options.ua);
    }
    async requestHtml(url) {
        let lastCode = 0;
        let challengeTried = false;
        let transientTried = false;
        for (let attempt = 0; attempt < 3; attempt++) {
            const response = await this.net.req(url, {
                headers: this.headers,
                timeout: REQUEST_TIMEOUT,
                callTimeout: REQUEST_TIMEOUT + 10000,
            });
            if (response.error) throw new Error(String(response.error));
            const code = response.code == null ? 0 : response.code;
            const content = String(response.content == null ? "" : response.content);
            lastCode = code;
            if (code >= 200 && code < 300) {
                if (!content) throw new Error("空响应");
                return content;
            }
            // 站点 JS 挑战页：HTTP 429 + document.cookie 脚本；补上 cookie 立即重试
            if (code === 429 && !challengeTried) {
                const cookies = parseChallengeCookies(content);
                if (cookies.length) {
                    this.addCookies(cookies);
                    challengeTried = true;
                    continue;
                }
            }
            // 其余 429/5xx：有界重试一次
            if ((code === 429 || code === 500 || code === 502 || code === 503) && !transientTried) {
                transientTried = true;
                if (this.net.sleep) await this.net.sleep(1500);
                continue;
            }
            throw new Error("HTTP " + code);
        }
        throw new Error("HTTP " + lastCode);
    }
    addCookies(pairs) {
        if (!this.headers) this.headers = Object.assign({}, HEADERS);
        const items = [];
        const index = {};
        const current = String(this.headers.Cookie || "").split(";");
        for (const part of current) {
            const pair = clean(part);
            if (!pair || pair.indexOf("=") < 0) continue;
            const name = pair.split("=")[0].trim();
            if (index[name] == null) {
                index[name] = items.length;
                items.push(pair);
            }
        }
        for (const pair of pairs) {
            const name = pair.split("=")[0].trim();
            if (index[name] == null) {
                index[name] = items.length;
                items.push(pair);
            } else {
                items[index[name]] = pair; // 同名则以挑战页给的值覆盖
            }
        }
        this.headers.Cookie = items.join("; ");
    }
    async homeContent(filter) {
        const classes = [
            { type_id: "rec", type_name: "推荐" },
            { type_id: "hot", type_name: "热播" },
            { type_id: "new", type_name: "最新" },
        ];
        for (const category of CATEGORIES) {
            classes.push({ type_id: category.id, type_name: category.name });
        }
        return filter ? { class: classes, filters: {} } : { class: classes };
    }
    async homeVideoContent() {
        const html = await this.requestHtml(SITE + HOME_PATH);
        const items = parseItems(html);
        items.sort((left, right) => compareNumericIdDesc(left.vod_id, right.vod_id));
        return { list: items.slice(0, 20) };
    }
    async categoryContent(tid, pg, filter, extend) {
        const typeId = String(tid == null ? "" : tid);
        const pageNo = Math.max(1, parseInt(pg, 10) || 1);
        if (typeId === "rec") {
            const html = await this.requestHtml(SITE + HOME_PATH);
            const items = parseItems(html);
            items.sort((left, right) => compareNumericIdDesc(left.vod_id, right.vod_id));
            return {
                list: items.slice(0, PAGE_SIZE),
                page: 1,
                pagecount: 1,
                limit: PAGE_SIZE,
            };
        }
        let url;
        if (typeId === "hot" || typeId === "new") {
            url = SITE + "/label/" + typeId + "/page/" + pageNo + ".html";
        } else {
            url = SITE + "/vodtype/" + typeId + "-" + pageNo + ".html";
        }
        const html = await this.requestHtml(url);
        const list = parseItems(html);
        return {
            list,
            page: pageNo,
            pagecount: pageCountFor(html, list, pageNo),
            limit: PAGE_SIZE,
        };
    }
    async searchContent(key, quick, pg) {
        const keyword = clean(key);
        if (!keyword) {
            return { list: [], page: 1, pagecount: 1, limit: PAGE_SIZE };
        }
        const pageNo = Math.max(1, parseInt(pg, 10) || 1);
        const url = SITE + "/s/" + encodeURIComponent(keyword) + "/page/" + pageNo + ".html";
        const html = await this.requestHtml(url);
        const list = parseItems(html);
        return {
            list,
            page: pageNo,
            pagecount: pageCountFor(html, list, pageNo),
            limit: PAGE_SIZE,
        };
    }
    async detailContent(ids) {
        const list = [];
        const values = Array.isArray(ids) ? ids : [ids];
        let lastError = null;
        for (const value of values) {
            const raw = String(value == null ? "" : value).trim();
            let id = videoIdFromHref(raw);
            if (!id) {
                const direct = /^(\d+)$/.exec(raw);
                if (direct) id = direct[1];
            }
            if (!id) continue;
            try {
                const html = await this.requestHtml(SITE + "/" + id + ".html");
                const item = parseDetail(html, id);
                if (item) list.push(item);
            } catch (error) {
                // 单个详情失败不应阻断同批其他条目，但需保留原因。
                lastError = error;
            }
        }
        if (!list.length) {
            const reason = lastError && (lastError.message || lastError);
            return { list: [], msg: reason ? "详情获取失败：" + reason : "详情获取失败" };
        }
        return { list };
    }
    playerContent(flag, id, vipFlags) {
        const url = clean(id);
        if (!/^https?:\/\//i.test(url)) return { parse: 0, jx: 0, msg: "无效播放地址" };
        return {
            parse: 0,
            jx: 0,
            url,
            header: {
                "User-Agent": (this.headers || HEADERS)["User-Agent"],
                Referer: SITE + "/",
            },
        };
    }
}
