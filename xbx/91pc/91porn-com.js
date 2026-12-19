// FongMi / OK影视 / 影视仓 QuickJS Spider
// 目标站点：https://91porn.com/index.php
// 适配 91porn 经典站：index.php / v.php?category=... / view_video.php?viewkey=...
// 播放地址可能直接出现在 #player_one source，也可能由 #player_one 的 sojson/md5 脚本写入。
// 本文件只解析站点公开页面，不绕过登录、付费或版权保护。

import { Spider, htmlQuery } from "catvod";

const DEFAULT_SITE = "https://91porn.com";
const REQUEST_TIMEOUT = 20000;
const UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";
const PAGE_SIZE = 20;

const CLASSES = [
    { type_id: "home", type_name: "首页", path: "/index.php" },
    { type_id: "watch", type_name: "最新", path: "/v.php?next=watch" },
    { type_id: "top", type_name: "本月最热", path: "/v.php?category=top&viewtype=basic" },
    { type_id: "hot", type_name: "当前最热", path: "/v.php?category=hot&viewtype=basic" },
    { type_id: "rf", type_name: "最近加精", path: "/v.php?category=rf&viewtype=basic" },
    { type_id: "rp", type_name: "最近得分", path: "/v.php?category=rp&viewtype=basic" },
    { type_id: "long", type_name: "10分钟以上", path: "/v.php?category=long&viewtype=basic" },
    { type_id: "md", type_name: "本月讨论", path: "/v.php?category=md&viewtype=basic" },
    { type_id: "tf", type_name: "本月收藏", path: "/v.php?category=tf&viewtype=basic" },
    { type_id: "mf", type_name: "收藏最多", path: "/v.php?category=mf&viewtype=basic" },
    { type_id: "hd", type_name: "高清", path: "/v.php?category=hd&viewtype=basic" },
    { type_id: "settings", type_name: "设置", path: "" },
];

const SETTING_COOKIE = "setting://cookie";
let MEM_COOKIE = "";

function isSettingId(value) {
    return /^setting:\/\//i.test(clean(value));
}

function maskCookie(value) {
    const text = clean(value);
    if (!text) return "";
    return text.length <= 14 ? text : text.slice(0, 8) + "…" + text.slice(-4);
}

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

function viewKey(value) {
    const text = clean(value);
    let match = /(?:[?&]|^)viewkey=([^&#]+)/i.exec(text);
    if (match) return decodeURIComponent(match[1]);
    match = /\/video\/view\/([^/?#]+)/i.exec(text);
    if (match) return match[1];
    return "";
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

function durationFromText(value) {
    const text = clean(value);
    const match = /(?:时长|时间|Duration)\s*[:：]?\s*(\d{1,2}:\d{2}(?::\d{2})?)/i.exec(text);
    if (match) return match[1];
    const bracketed = /\[(\d{1,2}:\d{2}(?::\d{2})?)\]/.exec(text);
    return bracketed ? bracketed[1] : "";
}

// ---------- 91porn player script 的 sojson / md5 解码 ----------
const B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

function base64ToBytes(value) {
    const text = String(value || "").replace(/[^A-Za-z0-9+/=]/g, "");
    const out = [];
    for (let i = 0; i < text.length; i += 4) {
        const a = B64.indexOf(text.charAt(i));
        const b = B64.indexOf(text.charAt(i + 1));
        const c = B64.indexOf(text.charAt(i + 2));
        const d = B64.indexOf(text.charAt(i + 3));
        if (a < 0 || b < 0) continue;
        out.push((a << 2) | (b >> 4));
        if (c >= 0) out.push(((b & 15) << 4) | (c >> 2));
        if (d >= 0) out.push(((c & 3) << 6) | d);
    }
    return out;
}

function atobString(value) {
    const bytes = base64ToBytes(value);
    let out = "";
    for (const byte of bytes) out += String.fromCharCode(byte);
    return out;
}

// 从 womengnan/91porn 的 parse_src.py 中提取的 sojson.v5 strencode 逻辑：
// 先 base64 解码，再与 key 循环异或，最后再 base64 解码。
function sojsonStrencode(encoded, key) {
    const first = atobString(encoded);
    let code = "";
    for (let i = 0; i < first.length; i++) {
        code += String.fromCharCode(first.charCodeAt(i) ^ key.charCodeAt(i % key.length));
    }
    return atobString(code);
}

function unescapeJsString(value) {
    return String(value == null ? "" : value)
        .replace(/\\x([0-9a-f]{2})/gi, function (all, hex) {
            return String.fromCharCode(parseInt(hex, 16));
        })
        .replace(/\\u([0-9a-f]{4})/gi, function (all, hex) {
            return String.fromCharCode(parseInt(hex, 16));
        })
        .replace(/\\\//g, "/");
}

function extractSourceFromFragment(fragment) {
    const text = unescapeJsString(String(fragment || ""));
    let match = /<source\b[^>]*\bsrc\s*=\s*['"]([^'"]+)['"]/i.exec(text);
    if (match) return decodeEntities(match[1]);
    match = /<video\b[^>]*\bsrc\s*=\s*['"]([^'"]+)['"]/i.exec(text);
    if (match) return decodeEntities(match[1]);
    match = /(https?:\/\/[^"'\\\s<>]+\.(?:m3u8|mp4)(?:\?[^"'\\\s<>]*)?)/i.exec(text);
    return match ? decodeEntities(match[1]) : "";
}

function decodeStrencodeCall(script) {
    const text = decodeEntities(String(script || ""));
    const match = /strencode\s*\(\s*(['"])([\s\S]*?)\1\s*,\s*(['"])([\s\S]*?)\3\s*\)/i.exec(text);
    if (!match) return "";
    try {
        const output = sojsonStrencode(unescapeJsString(match[2]), unescapeJsString(match[4]));
        return extractSourceFromFragment(output);
    } catch (error) {
        return "";
    }
}

// ---------- 页面解析 ----------

function parseList(html, site) {
    const result = htmlQuery(html, {
        queries: {
            links: {
                selector: "a[href]",
                maxRows: 1024,
                fields: {
                    href: { attribute: "href" },
                    title: { attribute: "title" },
                    titleSpan: { selector: ".video-title" },
                    durationSpan: { selector: "span.duration" },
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
        if (!/view_video\.php|viewkey=|\/video\/view\//i.test(href)) continue;
        let key = viewKey(href);
        if (!key) continue;
        // 保留列表链接里的 c= 令牌，否则详情页会被 Cloudflare 挑战
        const id = toPath(href) || key;
        if (seen.has(id)) continue;
        let title = clean(decodeEntities(row.titleSpan)) || clean(decodeEntities(row.title)) || clean(decodeEntities(row.alt));
        if (!title) title = clean(decodeEntities(row.text));
        if (!title) continue;
        const pic = absoluteUrl(row.img, site) || absoluteUrl(row.img2, site) || absoluteUrl(row.img3, site);
        const remarks = clean(decodeEntities(row.durationSpan)) || durationFromText(row.text) || durationFromText(row.title);
        seen.add(id);
        output.push({
            vod_id: id,
            vod_name: title,
            vod_pic: pic,
            vod_remarks: formatDuration(remarks),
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
                maxRows: 300,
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

function firstText(value) {
    if (Array.isArray(value)) value = value.length ? value[0] : "";
    if (value && typeof value === "object") {
        return value.content || value.text || value.src || value.value || "";
    }
    return value || "";
}

function parseDetailMeta(html, site) {
    const result = htmlQuery(html, {
        queries: {
            h4: { selector: "#videodetails h4", maxRows: 8, fields: { text: {} } },
            h1: { selector: "h1", maxRows: 1, fields: { text: {} } },
            ogTitle: { selector: "meta[property='og:title']", maxRows: 1, fields: { content: { attribute: "content" } } },
            ogImage: { selector: "meta[property='og:image']", maxRows: 1, fields: { content: { attribute: "content" } } },
            desc: { selector: "meta[name='description']", maxRows: 1, fields: { content: { attribute: "content" } } },
            boxPart: { selector: ".boxPart", maxRows: 8, fields: { text: {} } },
        },
    });
    let title = clean(decodeEntities(firstText(result.h4)));
    if (!title) title = clean(decodeEntities(firstText(result.ogTitle)));
    if (!title) title = clean(decodeEntities(firstText(result.h1)));
    const image = clean(decodeEntities(firstText(result.ogImage)));
    const desc = clean(decodeEntities(firstText(result.desc)));
    const duration = durationFromText(firstText(result.boxPart));
    return { title: title, image: image, desc: desc, duration: formatDuration(duration) };
}

function collectSources(html) {
    const list = [];
    const seen = new Set();
    const add = function (value) {
        let url = clean(decodeEntities(value));
        if (!url) return;
        if (url.startsWith("//")) url = "https:" + url;
        if (!/^https?:\/\//i.test(url)) return;
        if (!/\.(m3u8|mp4)(?:\?|$)/i.test(url)) return;
        if (seen.has(url)) return;
        seen.add(url);
        list.push(url);
    };
    const queries = [
        { name: "a", selector: "#player_one source[src]" },
        { name: "b", selector: "#player_one_html5_api source[src]" },
        { name: "c", selector: "#player_one video[src]" },
        { name: "d", selector: "#player_one_html5_api" },
    ];
    for (const item of queries) {
        let result;
        try {
            result = htmlQuery(html, {
                queries: {
                    items: {
                        selector: item.selector,
                        maxRows: 20,
                        fields: { src: { attribute: "src" } },
                    },
                },
            });
        } catch (error) {
            continue;
        }
        const rows = Array.isArray(result.items) ? result.items : [];
        for (const row of rows) add(row.src);
    }
    return list;
}

function collectScripts(html) {
    const result = htmlQuery(html, {
        queries: {
            scripts: {
                selector: "#player_one script",
                maxRows: 12,
                fields: { text: {} },
            },
        },
    });
    const rows = Array.isArray(result.scripts) ? result.scripts : [];
    return rows.map(function (row) { return String(row.text == null ? "" : row.text); });
}

// ---------- Spider ----------

class Porn91Com extends Spider {
    constructor() {
        super();
        this.site = DEFAULT_SITE;
        this.fallback = "";
        this.baseCookie = "language=cn_CN";
        this.cookie = "language=cn_CN";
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
        if (config.cookie) this.baseCookie = String(config.cookie);
        this.cookie = this.baseCookie;
        // 优先使用「设置 → 登录 Cookie」里保存的值
        let saved = "";
        try {
            saved = clean(this.local.get("cookie"));
        } catch (error) {
            saved = MEM_COOKIE;
        }
        if (saved) this.cookie = saved;
    }

    hasLoginCookie() {
        const value = String(this.cookie || "").replace(/language\s*=\s*[^;]*;?/ig, "").trim();
        return value.length > 0;
    }

    settingItem() {
        const has = this.hasLoginCookie();
        return {
            vod_id: SETTING_COOKIE,
            vod_name: "登录 Cookie",
            vod_pic: "",
            vod_remarks: has ? "已设置（点开修改）" : "未设置（点开填写）",
        };
    }

    settingDetail() {
        const has = this.hasLoginCookie();
        const state = has
            ? "已设置：" + maskCookie(String(this.cookie || "").replace(/language\s*=\s*[^;]*;?/ig, "").trim())
            : "未设置（游客只能看 10 天前的视频）";
        return {
            list: [{
                vod_id: SETTING_COOKIE,
                vod_name: "登录 Cookie",
                vod_pic: "",
                vod_content: "用途：把浏览器登录 91porn.com 后的 Cookie 粘贴进来，保存后可观看 10 天内新视频。\n操作：点下方「填写登录 Cookie」粘贴并保存即生效；再点「清除登录 Cookie」恢复游客。\n当前：" + state,
                vod_remarks: has ? "已设置" : "未设置",
                vod_play_from: "设置",
                vod_play_url: "填写登录 Cookie$" + SETTING_COOKIE + "/input#清除登录 Cookie$" + SETTING_COOKIE + "/clear",
            }],
        };
    }

    async handleSettingAction(action) {
        if (/\/clear$/i.test(action)) {
            MEM_COOKIE = "";
            try {
                this.local.delete("cookie");
            } catch (error) {
                // 无 local 时只清内存
            }
            this.cookie = this.baseCookie;
            return { parse: 0, jx: 0, msg: "已清除登录 Cookie，恢复为游客" };
        }
        if (typeof this.dialog !== "function") return { parse: 0, jx: 0, msg: "当前 App 不支持对话框，无法输入 Cookie" };
        let result;
        try {
            result = await this.dialog({
                title: "登录 Cookie",
                message: "粘贴浏览器登录 91porn.com 后的 Cookie（整段粘贴，含登录状态）。保存后立即生效。",
                inputs: [{
                    name: "cookie",
                    label: "Cookie",
                    type: "textarea",
                    value: this.hasLoginCookie() ? String(this.cookie) : "",
                    helperText: "例如 language=cn_CN; PHPSESSID=…",
                    maxLength: 8000,
                }],
                buttons: [
                    { id: "save", label: "保存" },
                    { id: "cancel", label: "取消" },
                ],
            });
        } catch (error) {
            return { parse: 0, jx: 0, msg: "打开对话框失败：" + (error && error.message ? error.message : error) };
        }
        if (!result) return { parse: 0, jx: 0, msg: "已取消" };
        let value = clean(result.values && result.values.cookie);
        if (clean(result.button) !== "save" || !value) return { parse: 0, jx: 0, msg: "已取消，Cookie 未改变" };
        value = value.replace(/;\s*$/, "");
        if (!/language\s*=/i.test(value)) value += "; language=cn_CN";
        this.cookie = value;
        MEM_COOKIE = value;
        try {
            this.local.set("cookie", value);
        } catch (error) {
            // 无 local 时仅当前会话生效
        }
        return { parse: 0, jx: 0, msg: "已保存登录 Cookie（" + value.length + " 字符），重新进入可看新视频" };
    }

    headers(referer) {
        return {
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Referer": referer || (this.site + "/"),
            "Cookie": this.cookie,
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
        return "/v.php?category=" + encodeURIComponent(typeId) + "&viewtype=basic";
    }

    pagePath(type, page) {
        const current = Math.max(1, parseInt(page, 10) || 1);
        const base = this.classPath(type);
        if (current === 1) return base;
        if (base.indexOf("?") >= 0) return base + "&page=" + current;
        return base + "?page=" + current;
    }

    searchPath(keyword, page) {
        const current = Math.max(1, parseInt(page, 10) || 1);
        let path = "/search.php?search_query=" + encodeURIComponent(clean(keyword));
        if (current > 1) path += "&page=" + current;
        return path;
    }

    async homeContent(filter) {
        const classes = CLASSES.map(function (item) {
            return { type_id: item.type_id, type_name: item.type_name };
        });
        return filter ? { class: classes, filters: {} } : { class: classes };
    }

    async homeVideoContent() {
        try {
            const result = await this.getHtml("/index.php");
            if (result.code < 200 || result.code >= 300) return { list: [] };
            return { list: parseList(result.text, this.site) };
        } catch (error) {
            return { list: [] };
        }
    }

    async categoryContent(type, page, filter, extend) {
        if (clean(type) === "settings") {
            return { page: 1, pagecount: 1, limit: PAGE_SIZE, total: 1, list: [this.settingItem()] };
        }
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
        let result;
        try {
            result = await this.getHtml(this.searchPath(key, current));
        } catch (error) {
            result = { code: 0, text: "" };
        }
        let html = result.code >= 200 && result.code < 300 ? result.text : "";
        let list = parseList(html, this.site);
        // 部分镜像把搜索入口放在 v.php?search_query=...，首个路径无结果时再试一次。
        if (!list.length) {
            let alt = "/v.php?search_query=" + encodeURIComponent(key);
            if (current > 1) alt += "&page=" + current;
            const second = await this.getHtml(alt);
            if (second.code >= 200 && second.code < 300) {
                const secondList = parseList(second.text, this.site);
                if (secondList.length) {
                    html = second.text;
                    list = secondList;
                }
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

    async resolveScript(script) {
        const text = String(script == null ? "" : script);
        if (!text.trim()) return "";

        // 新格式：document.write(strencode2("%3c%73%6f%75%72%63%65..."))
        const percent = /strencode2?\s*\(\s*(['"])([\s\S]*?)\1\s*\)/i.exec(text);
        if (percent) {
            try {
                const decoded = decodeURIComponent(percent[2]);
                const src = decoded ? extractSourceFromFragment(decoded) : "";
                if (src) return src;
            } catch (error) {
                // 继续走原有逻辑
            }
        }

        const direct = decodeStrencodeCall(text);
        if (direct) return direct;

        // 先尝试用页面/脚本自带的 sojson 解码器执行 document.write 表达式。
        let decoder = "";
        try {
            const js = await this.getText("/js/md5.js");
            if (js.code >= 200 && js.code < 300) decoder = js.text;
        } catch (error) {
            decoder = "";
        }

        let captured = "";
        const doc = {
            write: function (value) { captured += String(value == null ? "" : value); },
        };
        const atobFn = function (value) { return atobString(value); };
        const consoleShim = { log: function () {}, warn: function () {}, error: function () {} };
        try {
            let body = text.trim();
            if (/^document\.write\s*\(/i.test(body)) {
                body = body.replace(/^document\.write\s*\(/i, "").replace(/\)\s*;?\s*$/, "");
            }
            const source = (decoder ? decoder + "\n" : "") + "document.write(" + body + ");";
            const fn = new Function("document", "atob", "window", "console", source);
            fn(doc, atobFn, {}, consoleShim);
        } catch (error) {
            captured = "";
        }
        if (!captured) {
            // 脚本自身可能已经包含解码函数和 document.write 调用。
            try {
                const fn = new Function("document", "atob", "window", "console", text);
                fn(doc, atobFn, {}, consoleShim);
            } catch (error) {
                captured = "";
            }
        }
        return extractSourceFromFragment(captured);
    }

    async findPlayerSource(html) {
        const direct = collectSources(html);
        if (direct.length) return direct;

        const scripts = collectScripts(html);
        for (const script of scripts) {
            const source = await this.resolveScript(script);
            if (source) return [source];
        }

        // 分享链接页：旧版页面在 #linkForm2 #fm-video_link 里给出分享地址。
        const share = htmlQuery(html, {
            queries: {
                links: {
                    selector: "#linkForm2 #fm-video_link",
                    maxRows: 3,
                    fields: {
                        href: { attribute: "href" },
                        value: { attribute: "value" },
                        text: {},
                    },
                },
            },
        });
        const rows = Array.isArray(share.links) ? share.links : [];
        for (const row of rows) {
            let shareUrl = clean(decodeEntities(row.href)) || clean(decodeEntities(row.value)) || clean(decodeEntities(row.text));
            if (!shareUrl) continue;
            shareUrl = absoluteUrl(shareUrl, this.site);
            if (!/^https?:\/\//i.test(shareUrl)) continue;
            const result = await this.getText(shareUrl, this.site);
            if (result.code < 200 || result.code >= 300) continue;
            const shared = collectSources(result.text);
            if (shared.length) return shared;
            const sharedScripts = collectScripts(result.text);
            for (const script of sharedScripts) {
                const source = await this.resolveScript(script);
                if (source) return [source];
            }
        }
        return [];
    }

    async detailContent(ids) {
        const raw = clean(Array.isArray(ids) ? ids[0] : ids);
        if (isSettingId(raw)) return this.settingDetail();
        let key = viewKey(raw);
        if (!key && /^[A-Za-z0-9]+$/.test(raw)) key = raw;
        if (!key) return { list: [], msg: "缺少 viewkey" };

        // 列表里的链接带 c= 令牌，直接用；只有裸 viewkey 时才拼基础地址
        const hasLink = /view_video\.php\?/i.test(raw) || raw.indexOf("viewkey=") >= 0;
        const detailPath = hasLink ? toPath(raw) : ("/view_video.php?viewkey=" + encodeURIComponent(key));
        const pageUrl = this.site + detailPath;
        let result;
        try {
            result = await this.getHtml(detailPath, this.site + "/");
        } catch (error) {
            result = { code: 0, text: "" };
        }
        if (result.code < 200 || result.code >= 300) {
            return { list: [], msg: "详情页请求失败（HTTP " + result.code + "）" };
        }
        const html = result.text;
        const meta = parseDetailMeta(html, this.site);
        let sources = [];
        try {
            sources = await this.findPlayerSource(html);
        } catch (error) {
            sources = [];
        }
        const loginLimited = !sources.length && /仅限登录用户观看|游客可以观看/.test(html);
        const parts = [];
        for (let i = 0; i < sources.length; i++) {
            parts.push((sources.length > 1 ? "线路" + (i + 1) : "视频") + "$" + sources[i]);
        }
        if (!parts.length) {
            // 需登录的新视频仍给出详情与一条提示线路；其余情况让 playerContent 再尝试一次。
            parts.push((loginLimited ? "需登录" : "视频") + "$" + pageUrl);
        }
        const content = [];
        if (meta.desc && !/^Free porn video, free amateur video, free xxx video$/i.test(meta.desc)) content.push(meta.desc);
        if (meta.duration) content.push("时长：" + meta.duration);
        if (loginLimited) content.push("该视频发布时间不足 10 天，仅登录用户可播放（游客只能看 10 天前的视频）；登录后把 Cookie 填入配置 ext.cookie 即可");

        return {
            list: [{
                vod_id: key,
                vod_name: meta.title || ("91Porn " + key),
                vod_pic: meta.image ? absoluteUrl(meta.image, this.site) : "",
                vod_content: content.join("；"),
                vod_remarks: meta.duration || "",
                vod_play_from: "91Porn",
                vod_play_url: parts.join("#"),
            }],
        };
    }

    async playerContent(flag, id) {
        const rawId = clean(decodeEntities(id));
        if (isSettingId(rawId)) return await this.handleSettingAction(rawId);
        let url = rawId;
        if (!/^https?:\/\//i.test(url)) {
            if (url.startsWith("/")) url = this.site + url;
            else if (/^[A-Za-z0-9]+$/.test(url)) url = this.site + "/view_video.php?viewkey=" + encodeURIComponent(url);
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
        if (/view_video\.php\?/i.test(url)) {
            try {
                const result = await this.getText(url, this.site);
                if (result.code >= 200 && result.code < 300) {
                    const sources = await this.findPlayerSource(result.text);
                    if (sources.length) {
                        return {
                            parse: 0,
                            jx: 0,
                            url: sources[0],
                            header: { "User-Agent": UA, "Referer": url },
                        };
                    }
                }
            } catch (error) {
                // 失败时交给 TVBox 的解析器。
            }
        }
        return {
            parse: 1,
            jx: 1,
            url: url,
            header: { "User-Agent": UA, "Referer": this.site + "/" },
        };
    }
}

export default class Porn91ComSpider extends Porn91Com {}
