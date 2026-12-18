// FongMi / OK影视 / 影视仓 QuickJS Spider
// 目标站点：https://eju.avnyg2.quest/cn/home/web/
// 仅实现公开页面解析；站内内容与版权归原站点所有。
import { Spider, htmlQuery } from "catvod";
const SITE = "https://eju.avnyg2.quest";
const BASE = "/cn/home/web/index.php";
const HOME = SITE + "/cn/home/web/";
const PAGE_SIZE = 30;
const REQUEST_TIMEOUT = 20000;
const HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9",
    // 站点 JS 挑战页要求的通行 cookie（否则返回 429 挑战页），_v 参数并非必需
    "Cookie": "_vpass=1",
};
const CATEGORIES = [
    { id: "21", name: "女神学生" },
    { id: "22", name: "美女直播" },
    { id: "23", name: "人妻系列" },
    { id: "24", name: "强奸乱伦" },
    { id: "25", name: "自拍偷拍" },
    { id: "26", name: "制服诱惑" },
    { id: "27", name: "巨乳系列" },
    { id: "28", name: "自慰系列" },
    { id: "29", name: "国产视频" },
    { id: "30", name: "无码视频" },
    { id: "31", name: "有码视频" },
    { id: "32", name: "中文字幕" },
    { id: "33", name: "日韩精品" },
    { id: "34", name: "欧美精品" },
    { id: "35", name: "动漫精品" },
    { id: "36", name: "三级伦理" },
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
    const match = /\/vod\/play\/id\/(\d+)\//.exec(String(value == null ? "" : value));
    return match ? match[1] : "";
}
function parseItems(html) {
    const result = htmlQuery(html, {
        queries: {
            items: {
                selector: ".list-videos div.item",
                maxRows: 1024,
                fields: {
                    href: { selector: 'a[href*="/vod/play/id/"]', attribute: "href" },
                    title: { selector: 'a[href*="/vod/play/id/"]', attribute: "title" },
                    titleText: { selector: "strong.title" },
                    pic: { selector: "img", attribute: "data-original" },
                    picLazy: { selector: "img", attribute: "src" },
                    date: { selector: ".duration" },
                    rating: { selector: ".rating" },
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
        const title = clean(row.title) || clean(row.titleText);
        if (!title) continue;
        let pic = clean(row.pic);
        if (!pic || /^data:/i.test(pic)) pic = clean(row.picLazy);
        if (/^data:/i.test(pic)) pic = "";
        const date = clean(row.date);
        const rating = clean(row.rating);
        const remarks = [date, rating].filter(Boolean).join(" · ");
        seen.add(id);
        output.push({
            vod_id: id,
            vod_name: title,
            vod_pic: absoluteUrl(pic),
            vod_remarks: remarks,
        });
    }
    return output;
}
function maxPageFromHtml(html) {
    const start = html.indexOf('class="pagination');
    const scope = start >= 0 ? html.slice(start, start + 6000) : html;
    let max = 1;
    const re = /\/page\/(\d+)(?:\.html|\/)/g;
    let match;
    while ((match = re.exec(scope)) !== null) {
        const value = parseInt(match[1], 10);
        if (Number.isFinite(value) && value > max) max = value;
    }
    return max;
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
function parsePlayerData(html) {
    const key = /var\s+player_data\s*=\s*/.exec(html);
    if (!key) return null;
    const start = html.indexOf("{", key.index + key[0].length);
    if (start < 0) return null;
    let depth = 0;
    let inString = false;
    let quote = "";
    for (let i = start; i < html.length; i++) {
        const ch = html[i];
        if (inString) {
            if (ch === "\\") i++;
            else if (ch === quote) inString = false;
            continue;
        }
        if (ch === '"' || ch === "'") {
            inString = true;
            quote = ch;
        } else if (ch === "{") {
            depth++;
        } else if (ch === "}") {
            depth--;
            if (depth === 0) {
                try {
                    return JSON.parse(html.slice(start, i + 1));
                } catch (error) {
                    return null;
                }
            }
        }
    }
    return null;
}
function parseDetail(html, id) {
    const data = parsePlayerData(html);
    if (!data || !data.url) return null;
    const result = htmlQuery(html, {
        queries: {
            heading: {
                selector: "h1",
                maxRows: 1,
                fields: { text: {} },
            },
            info: {
                selector: ".video-info .info",
                maxRows: 1,
                fields: { text: {} },
            },
            tags: {
                selector: ".video-info .info .item a",
                maxRows: 30,
                fields: { text: {} },
            },
        },
    });
    const heading = Array.isArray(result.heading) && result.heading.length ? result.heading[0] : null;
    let title = clean(heading && heading.text).replace(/^《|》$/g, "").trim();
    if (!title) title = clean(data.video_title);
    if (!title) return null;
    const infoText = Array.isArray(result.info) && result.info.length ? clean(result.info[0].text) : "";
    const views = /浏览:\s*(\d+)/.exec(infoText);
    const date = /加入日期:\s*(20\d{2}-\d{2}-\d{2})/.exec(infoText);
    const duration = /时长:\s*([0-9:]+)/.exec(infoText);
    const descMatch = /描述:\s*<em>([\s\S]*?)<\/em>/.exec(html);
    const description = descMatch ? clean(descMatch[1].replace(/<[^>]+>/g, " ")) : "";
    const tags = [];
    for (const item of result.tags || []) {
        const value = clean(item.text);
        if (value && tags.indexOf(value) < 0) tags.push(value);
    }
    const contentParts = [];
    if (description) contentParts.push(description);
    if (tags.length) contentParts.push("标签：" + tags.join("、"));
    if (views) contentParts.push("浏览：" + views[1]);
    const playUrl = absoluteUrl(data.url);
    const poster = absoluteUrl(data.pic);
    return {
        vod_id: id,
        vod_name: title,
        vod_pic: poster,
        vod_year: date ? date[1].slice(0, 4) : "",
        vod_area: "",
        vod_actor: "",
        vod_content: contentParts.join("；"),
        vod_remarks: views ? views[1] + " 次浏览" : (duration ? duration[1] : ""),
        type_name: tags[0] || "",
        vod_play_from: "线路1",
        vod_play_url: "正片$" + playUrl,
    };
}
export default class Eju extends Spider {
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
        const classes = [{ type_id: "rec", type_name: "推荐" }];
        for (const category of CATEGORIES) {
            classes.push({ type_id: category.id, type_name: category.name });
        }
        return filter ? { class: classes, filters: {} } : { class: classes };
    }
    async homeVideoContent() {
        const html = await this.requestHtml(HOME);
        return { list: parseItems(html).slice(0, 20) };
    }
    async categoryContent(tid, pg, filter, extend) {
        const typeId = String(tid == null ? "" : tid);
        const pageNo = Math.max(1, parseInt(pg, 10) || 1);
        if (typeId === "rec") {
            const html = await this.requestHtml(HOME);
            return {
                list: parseItems(html).slice(0, PAGE_SIZE),
                page: 1,
                pagecount: 1,
                limit: PAGE_SIZE,
            };
        }
        const url = pageNo === 1
            ? SITE + BASE + "/vod/type/id/" + typeId + ".html"
            : SITE + BASE + "/vod/type/id/" + typeId + "/page/" + pageNo + ".html";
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
        const url = SITE + BASE + "/vod/search/page/" + pageNo + "/wd/" + encodeURIComponent(keyword) + ".html";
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
                const html = await this.requestHtml(SITE + BASE + "/vod/play/id/" + id + "/sid/1/nid/1.html");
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
