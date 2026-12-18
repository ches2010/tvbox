// FongMi / OK影视 / 影视仓 QuickJS Spider
// 目标站点：https://mjv001.com/zh/（18AV 镜像）
// 站点为 18AV：列表与详情是 HTML，播放器 id 经过 AES-128-CBC 加密。
// 仅解析公开页面；内容与版权归原站点及权利人所有。

import { Spider, htmlQuery } from "catvod";

const DEFAULT_SITE = "https://mjv001.com";
const MIRROR_SITES = ["https://mjv001.com", "https://mjv015.com"];
const AGE_COOKIE = "YES_Eighteen=IamOverEighteenYearsOld";
const PAGE_SIZE = 24;
const REQUEST_TIMEOUT = 30000;

const UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";

const CLASSES = [
    { type_id: "chinese", type_name: "中文字幕" },
    { type_id: "censored", type_name: "有碼AV" },
    { type_id: "uncensored", type_name: "無碼AV" },
    { type_id: "reducing-mosaic", type_name: "無碼破解" },
    { type_id: "amateurjav", type_name: "素人AV" },
    { type_id: "animation", type_name: "H動畫" },
    { type_id: "dt", type_name: "國產自拍" },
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

function isContentPath(path) {
    return /^\/[a-z]{2}\/[a-z0-9-]+_content\/\d+\/[^/]+\.html$/i.test(String(path || ""));
}

function parsePageCount(html) {
    let max = 0;
    const re = /_(?:list|search)\/all\/(?:[^"'\/]+\/)*(\d+)\.html/g;
    let match;
    while ((match = re.exec(html)) !== null) {
        const value = parseInt(match[1], 10);
        if (Number.isFinite(value) && value > max) max = value;
    }
    return max > 0 ? max : 1;
}

function parseJsonLd(html) {
    const match = /<script[^>]*type=["']application\/ld\+json["'][^>]*>([\s\S]*?)<\/script>/i.exec(html);
    if (!match) return {};
    try {
        let data = JSON.parse(match[1].trim());
        if (Array.isArray(data)) data = data.find(function (item) {
            return item && (item["@type"] === "VideoObject" || item.name);
        }) || {};
        return data && typeof data === "object" ? data : {};
    } catch (error) {
        return {};
    }
}

function safeQuery(html, plan) {
    try {
        return htmlQuery(html, plan);
    } catch (error) {
        // htmlQuery 对 maxRows／输出长度是硬上限，超限会抛异常；退回正则解析。
        return null;
    }
}

function parseListFallback(html, site) {
    const output = [];
    const seen = new Set();
    const blocks = html.split(/<div[^>]+class=["'][^"']*\bpost\b[^"']*["']/).slice(1);
    for (const block of blocks) {
        const href = /href=["']([^"']*_content\/[^"']+)["']/.exec(block);
        if (!href) continue;
        const path = toPath(href[1]);
        if (!isContentPath(path) || seen.has(path)) continue;
        const titleMatch = /<h3[^>]*>[\s\S]*?<a[^>]*>([\s\S]*?)<\/a>/.exec(block);
        const name = clean(decodeEntities(titleMatch ? titleMatch[1].replace(/<[^>]+>/g, " ") : ""));
        if (!name) continue;
        const picMatch = /<img[^>]+(?:data-src|src)=["']([^"']+)["']/.exec(block);
        const dateMatch = /class=["'][^"']*meta[^"']*["'][^>]*>([\s\S]*?)<\/div>/.exec(block);
        seen.add(path);
        output.push({
            vod_id: path,
            vod_name: name,
            vod_pic: absoluteUrl(picMatch ? picMatch[1] : "", site),
            vod_remarks: clean(decodeEntities(dateMatch ? dateMatch[1] : "")),
        });
    }
    return output;
}

function parseList(html, site) {
    const result = safeQuery(html, {
        queries: {
            posts: {
                selector: "div.post",
                maxRows: 512,
                fields: {
                    href: { selector: 'a[href*="_content/"]', attribute: "href" },
                    title: { selector: "h3 a" },
                    pic: { selector: "img.thumb", attribute: "src" },
                    picLazy: { selector: "img", attribute: "data-src" },
                    date: { selector: ".meta" },
                },
            },
        },
    });
    if (!result) return parseListFallback(html, site);

    const rows = Array.isArray(result.posts) ? result.posts : [];
    const output = [];
    const seen = new Set();
    for (const row of rows) {
        const path = toPath(row.href || row.link);
        if (!isContentPath(path) || seen.has(path)) continue;

        const name = clean(decodeEntities(row.title));
        if (!name) continue;

        seen.add(path);
        output.push({
            vod_id: path,
            vod_name: name,
            vod_pic: absoluteUrl(row.pic || row.picLazy || "", site),
            vod_remarks: clean(decodeEntities(row.date)),
        });
    }
    if (!output.length) return parseListFallback(html, site);
    return output;
}

function parseDetail(html, id, site) {
    const query = safeQuery(html, {
        queries: {
            title: {
                selector: "h1",
                maxRows: 8,
                fields: { text: {} },
            },
            meta: {
                selector: ".posts-inner-details-text",
                maxRows: 32,
                fields: { text: {} },
            },
            actor: {
                selector: ".actor-right-details-images",
                maxRows: 8,
                fields: { text: {} },
            },
        },
    });
    const pick = function (list) {
        return Array.isArray(list) && list.length ? list[0] : null;
    };
    const titleRow = query ? pick(query.title) : null;
    const metaRow = query ? pick(query.meta) : null;
    const actorRow = query ? pick(query.actor) : null;

    let title = clean(decodeEntities(titleRow && titleRow.text));
    let metaText = clean(decodeEntities(metaRow && metaRow.text));
    let actorText = clean(decodeEntities(actorRow && actorRow.text));

    // htmlQuery 不可用或未命中时用正则兜底（页面有多个 h1／重复 class）。
    if (!title) {
        const match = /<h1[^>]*>([\s\S]*?)<\/h1>/i.exec(html);
        if (match) title = clean(decodeEntities(match[1].replace(/<[^>]+>/g, " ")));
    }
    if (!metaText) {
        const match = /class=["'][^"']*posts-inner-details-text[^"']*["'][^>]*>([\s\S]*?)<\/div>/i.exec(html);
        if (match) metaText = clean(decodeEntities(match[1].replace(/<[^>]+>/g, " ")));
    }
    if (!actorText) {
        const match = /class=["'][^"']*actor-right-details-images[^"']*["'][^>]*>([\s\S]*?)<\/div>/i.exec(html);
        if (match) actorText = clean(decodeEntities(match[1].replace(/<[^>]+>/g, " ")));
    }

    const ld = parseJsonLd(html);
    if (!title) title = clean(decodeEntities(ld.name));
    if (!title) return null;

    const actor = actorText.replace(/^女優\s*/, "");

    const description = clean(decodeEntities(ld.description));
    const uploadDate = clean(ld.uploadDate);
    const date = uploadDate ? uploadDate.slice(0, 10) : "";

    let poster = clean(ld.thumbnailUrl);
    if (!poster) {
        const imgMatch = /https?:\/\/[^"'\s]+\.(?:jpg|jpeg|png|webp)/i.exec(html);
        poster = imgMatch ? imgMatch[0] : "";
    }

    const contentParts = [];
    if (description) contentParts.push(description);
    if (metaText) contentParts.push(metaText);

    return {
        vod_id: id,
        vod_name: title,
        vod_pic: absoluteUrl(poster, site),
        vod_year: date ? date.slice(0, 4) : "",
        vod_area: "日本",
        vod_actor: actor,
        vod_content: contentParts.join("；"),
        vod_remarks: date,
        type_name: "18AV",
    };
}

// ---------- AES-128-CBC / PKCS7 ----------

const SBOX = [
    0x63,0x7c,0x77,0x7b,0xf2,0x6b,0x6f,0xc5,0x30,0x01,0x67,0x2b,0xfe,0xd7,0xab,0x76,
    0xca,0x82,0xc9,0x7d,0xfa,0x59,0x47,0xf0,0xad,0xd4,0xa2,0xaf,0x9c,0xa4,0x72,0xc0,
    0xb7,0xfd,0x93,0x26,0x36,0x3f,0xf7,0xcc,0x34,0xa5,0xe5,0xf1,0x71,0xd8,0x31,0x15,
    0x04,0xc7,0x23,0xc3,0x18,0x96,0x05,0x9a,0x07,0x12,0x80,0xe2,0xeb,0x27,0xb2,0x75,
    0x09,0x83,0x2c,0x1a,0x1b,0x6e,0x5a,0xa0,0x52,0x3b,0xd6,0xb3,0x29,0xe3,0x2f,0x84,
    0x53,0xd1,0x00,0xed,0x20,0xfc,0xb1,0x5b,0x6a,0xcb,0xbe,0x39,0x4a,0x4c,0x58,0xcf,
    0xd0,0xef,0xaa,0xfb,0x43,0x4d,0x33,0x85,0x45,0xf9,0x02,0x7f,0x50,0x3c,0x9f,0xa8,
    0x51,0xa3,0x40,0x8f,0x92,0x9d,0x38,0xf5,0xbc,0xb6,0xda,0x21,0x10,0xff,0xf3,0xd2,
    0xcd,0x0c,0x13,0xec,0x5f,0x97,0x44,0x17,0xc4,0xa7,0x7e,0x3d,0x64,0x5d,0x19,0x73,
    0x60,0x81,0x4f,0xdc,0x22,0x2a,0x90,0x88,0x46,0xee,0xb8,0x14,0xde,0x5e,0x0b,0xdb,
    0xe0,0x32,0x3a,0x0a,0x49,0x06,0x24,0x5c,0xc2,0xd3,0xac,0x62,0x91,0x95,0xe4,0x79,
    0xe7,0xc8,0x37,0x6d,0x8d,0xd5,0x4e,0xa9,0x6c,0x56,0xf4,0xea,0x65,0x7a,0xae,0x08,
    0xba,0x78,0x25,0x2e,0x1c,0xa6,0xb4,0xc6,0xe8,0xdd,0x74,0x1f,0x4b,0xbd,0x8b,0x8a,
    0x70,0x3e,0xb5,0x66,0x48,0x03,0xf6,0x0e,0x61,0x35,0x57,0xb9,0x86,0xc1,0x1d,0x9e,
    0xe1,0xf8,0x98,0x11,0x69,0xd9,0x8e,0x94,0x9b,0x1e,0x87,0xe9,0xce,0x55,0x28,0xdf,
    0x8c,0xa1,0x89,0x0d,0xbf,0xe6,0x42,0x68,0x41,0x99,0x2d,0x0f,0xb0,0x54,0xbb,0x16,
];

const INV_SBOX = new Array(256);
for (let i = 0; i < 256; i++) INV_SBOX[SBOX[i]] = i;

function gmul(a, b) {
    let p = 0;
    for (let i = 0; i < 8; i++) {
        if (b & 1) p ^= a;
        const hi = a & 0x80;
        a = (a << 1) & 0xff;
        if (hi) a ^= 0x1b;
        b >>= 1;
    }
    return p;
}

const M9 = new Array(256);
const M11 = new Array(256);
const M13 = new Array(256);
const M14 = new Array(256);
for (let i = 0; i < 256; i++) {
    M9[i] = gmul(i, 9);
    M11[i] = gmul(i, 11);
    M13[i] = gmul(i, 13);
    M14[i] = gmul(i, 14);
}

function xtime(value) {
    return ((value << 1) ^ ((value & 0x80) ? 0x1b : 0)) & 0xff;
}

function subWord(value) {
    return (SBOX[(value >>> 24) & 255] << 24)
        | (SBOX[(value >>> 16) & 255] << 16)
        | (SBOX[(value >>> 8) & 255] << 8)
        | SBOX[value & 255];
}

function rotWord(value) {
    return ((value << 8) | (value >>> 24)) >>> 0;
}

function keyExpansion(key) {
    const w = new Array(44);
    for (let i = 0; i < 4; i++) {
        w[i] = ((key[4 * i] << 24) | (key[4 * i + 1] << 16) | (key[4 * i + 2] << 8) | key[4 * i + 3]) >>> 0;
    }
    let rcon = 1;
    for (let i = 4; i < 44; i++) {
        let temp = w[i - 1];
        if (i % 4 === 0) {
            temp = (subWord(rotWord(temp)) ^ (rcon << 24)) >>> 0;
            rcon = xtime(rcon);
        }
        w[i] = (w[i - 4] ^ temp) >>> 0;
    }
    return w;
}

function addRoundKey(state, w, round) {
    for (let c = 0; c < 4; c++) {
        const value = w[round * 4 + c];
        state[4 * c] ^= (value >>> 24) & 255;
        state[4 * c + 1] ^= (value >>> 16) & 255;
        state[4 * c + 2] ^= (value >>> 8) & 255;
        state[4 * c + 3] ^= value & 255;
    }
}

function invShiftRows(state) {
    for (let r = 1; r < 4; r++) {
        const row = [state[r], state[4 + r], state[8 + r], state[12 + r]];
        for (let c = 0; c < 4; c++) state[4 * c + r] = row[(c - r + 4) % 4];
    }
}

function invSubBytes(state) {
    for (let i = 0; i < 16; i++) state[i] = INV_SBOX[state[i]];
}

function invMixColumns(state) {
    for (let c = 0; c < 4; c++) {
        const i = 4 * c;
        const a0 = state[i];
        const a1 = state[i + 1];
        const a2 = state[i + 2];
        const a3 = state[i + 3];
        state[i] = M14[a0] ^ M11[a1] ^ M13[a2] ^ M9[a3];
        state[i + 1] = M9[a0] ^ M14[a1] ^ M11[a2] ^ M13[a3];
        state[i + 2] = M13[a0] ^ M9[a1] ^ M14[a2] ^ M11[a3];
        state[i + 3] = M11[a0] ^ M13[a1] ^ M9[a2] ^ M14[a3];
    }
}

function aesDecryptBlock(block, w) {
    const state = block.slice();
    addRoundKey(state, w, 10);
    for (let round = 9; round >= 1; round--) {
        invShiftRows(state);
        invSubBytes(state);
        addRoundKey(state, w, round);
        invMixColumns(state);
    }
    invShiftRows(state);
    invSubBytes(state);
    addRoundKey(state, w, 0);
    return state;
}

const B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

function base64ToBytes(value) {
    const text = String(value || "").replace(/[^A-Za-z0-9+/=]/g, "");
    const output = [];
    for (let i = 0; i < text.length; i += 4) {
        const a = B64.indexOf(text.charAt(i));
        const b = B64.indexOf(text.charAt(i + 1));
        const c = B64.indexOf(text.charAt(i + 2));
        const d = B64.indexOf(text.charAt(i + 3));
        output.push((a << 2) | (b >> 4));
        if (c >= 0) output.push(((b & 15) << 4) | (c >> 2));
        if (d >= 0) output.push(((c & 3) << 6) | d);
    }
    return output;
}

function asciiBytes(value) {
    const output = [];
    for (let i = 0; i < String(value).length; i++) output.push(String(value).charCodeAt(i) & 255);
    return output;
}

function decryptCbc(token, keyText, ivText) {
    const key = asciiBytes(keyText);
    const iv = asciiBytes(ivText);
    if (key.length !== 16 || iv.length !== 16) return "";
    const w = keyExpansion(key);
    const cipher = base64ToBytes(token);
    if (!cipher.length || cipher.length % 16 !== 0) return "";

    const plain = [];
    let previous = iv;
    for (let offset = 0; offset < cipher.length; offset += 16) {
        const block = cipher.slice(offset, offset + 16);
        const decrypted = aesDecryptBlock(block, w);
        for (let i = 0; i < 16; i++) plain.push(decrypted[i] ^ previous[i]);
        previous = block;
    }

    let pad = plain[plain.length - 1];
    if (!(pad >= 1 && pad <= 16)) pad = 0;
    const result = plain.slice(0, plain.length - pad);
    let text = "";
    for (const byte of result) text += String.fromCharCode(byte);
    return text;
}

function decryptToken(html, token) {
    const baseMatch = /hcdeedg252\s*=\s*(\d+)/.exec(html);
    const xorMatch = /hadeedg252\s*=\s*(\d+)/.exec(html);
    const keyMatch = /argdeqweqweqwe\s*=\s*'([^']+)'/.exec(html);
    const ivMatch = /hdddedg252\s*=\s*'([^']+)'/.exec(html);

    const base = baseMatch ? parseInt(baseMatch[1], 10) : 23;
    const xor = xorMatch ? parseInt(xorMatch[1], 10) : 17;
    const key = keyMatch ? keyMatch[1] : "";
    const iv = ivMatch ? ivMatch[1] : "";
    if (!token || !key || !iv) return "";

    const separator = String.fromCharCode(base + 97);
    const parts = String(token).split(separator);
    let payload = "";
    for (const part of parts) {
        const value = parseInt(part, base);
        if (!Number.isFinite(value)) return "";
        payload += String.fromCharCode(value ^ xor);
    }
    return decryptCbc(payload, key, iv);
}

function parseMvarr(html) {
    const blocks = [];
    const blockRe = /mvarr\['([^']+)'\]=\[\[([\s\S]*?)\]\s*,?\s*\];/g;
    let match;
    while ((match = blockRe.exec(html)) !== null) {
        const fields = [];
        const fieldRe = /'([^']*)'/g;
        let field;
        while ((field = fieldRe.exec(match[2])) !== null) fields.push(field[1]);
        if (fields.length < 4) continue;
        const token = fields[1];
        const prefix = fields[3];
        if (!token || !prefix || prefix.indexOf("play.php") < 0) continue;

        const resolutionMatch = /numresolution=(\d+)/.exec(prefix);
        blocks.push({
            key: match[1],
            token: token,
            prefix: prefix,
            resolution: resolutionMatch ? parseInt(resolutionMatch[1], 10) : 0,
        });
    }
    blocks.sort(function (a, b) {
        return b.resolution - a.resolution;
    });
    return blocks;
}

function parseVideoSources(html) {
    const sources = [];
    const seen = new Set();

    const objectRe = /\{[^{}]*\}/g;
    let objectMatch;
    while ((objectMatch = objectRe.exec(html)) !== null) {
        const block = objectMatch[0];
        if (block.indexOf("src") < 0) continue;
        const srcMatch = /src\s*:\s*['"]([^'"]+)['"]/i.exec(block);
        if (!srcMatch) continue;
        const src = clean(srcMatch[1]);
        if (!/^https?:\/\//i.test(src)) continue;
        const sizeMatch = /size\s*:\s*(\d+)/i.exec(block);
        const size = sizeMatch ? parseInt(sizeMatch[1], 10) : 0;
        if (seen.has(src)) continue;
        seen.add(src);
        sources.push({ url: src, size: Number.isFinite(size) ? size : 0 });
    }

    if (!sources.length) {
        const re = /https?:\/\/[^\s"'<>]+\.m3u8(?:\?[^\s"'<>]*)?/gi;
        let match;
        while ((match = re.exec(html)) !== null) {
            const src = match[0];
            if (seen.has(src)) continue;
            seen.add(src);
            sources.push({ url: src, size: 0 });
        }
    }

    sources.sort(function (a, b) {
        return b.size - a.size;
    });
    return sources;
}

function buildPlayUrl(sources) {
    const parts = [];
    const seen = new Set();
    for (const source of sources) {
        if (!source || !source.url || seen.has(source.url)) continue;
        seen.add(source.url);
        const label = source.size ? source.size + "P" : "正片";
        parts.push(label + "$" + source.url);
    }
    return parts.join("#");
}

export default class Mjv001 extends Spider {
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
        const mirrors = [this.site];
        for (const item of MIRROR_SITES) {
            if (mirrors.indexOf(item) < 0) mirrors.push(item);
        }
        this.mirrors = mirrors;
        this.ua = clean(this.options.ua) || UA;
    }

    requestHeaders(referer) {
        return {
            "User-Agent": this.ua,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Cookie": AGE_COOKIE,
            "Referer": referer || (this.site + "/zh/"),
        };
    }

    async fetchOnce(url, referer) {
        const response = await this.net.req(url, {
            headers: this.requestHeaders(referer),
            timeout: REQUEST_TIMEOUT,
            callTimeout: REQUEST_TIMEOUT + 15000,
        });
        if (response.error) throw new Error(String(response.error));

        const code = response.code;
        if (code === 404) return "";
        const body = String(response.content == null ? "" : response.content);
        if (code >= 200 && code < 300) return body;
        if ((code === 403 || code === 503) && /just a moment|cf-chl|challenge-platform|Attention Required/i.test(body)) {
            throw new Error("被 Cloudflare 拦截 (HTTP " + code + ")");
        }
        throw new Error("HTTP " + code);
    }

    async fetchHtml(url, referer) {
        const bases = [this.site];
        for (const item of this.mirrors) {
            if (bases.indexOf(item) < 0) bases.push(item);
        }
        let lastError = null;
        for (const base of bases) {
            const target = url.indexOf(this.site) === 0 ? base + url.slice(this.site.length) : url;
            try {
                const html = await this.fetchOnce(target, referer);
                if (base !== this.site && target !== url) {
                    // 换到可用镜像后记住，后续链接都用新域名。
                    this.site = base;
                }
                return html;
            } catch (error) {
                lastError = error;
            }
        }
        throw lastError || new Error("请求失败");
    }

    async homeContent(filter) {
        const classes = CLASSES.map(function (item) {
            return { type_id: item.type_id, type_name: item.type_name };
        });
        return filter ? { class: classes, filters: {} } : { class: classes };
    }

    async homeVideoContent() {
        const html = await this.fetchHtml(this.site + "/zh/");
        return { list: parseList(html, this.site).slice(0, 48) };
    }

    async categoryContent(tid, pg) {
        const typeId = String(tid == null ? "" : tid);
        const page = Math.max(1, parseInt(pg, 10) || 1);
        const url = this.site + "/zh/" + encodeURIComponent(typeId) + "_list/all/" + page + ".html";
        const html = await this.fetchHtml(url);
        const list = parseList(html, this.site);
        return {
            list: list,
            page: page,
            pagecount: list.length || page > 1 ? parsePageCount(html) : 1,
            limit: PAGE_SIZE,
        };
    }

    async searchContent(key, quick, pg) {
        const keyword = clean(key);
        if (!keyword) return { list: [], page: 1, pagecount: 1, limit: PAGE_SIZE };
        const page = Math.max(1, parseInt(pg, 10) || 1);
        const url = this.site + "/zh/fc_search/all/" + encodeURIComponent(keyword) + "/" + page + ".html";
        const html = await this.fetchHtml(url);
        const list = parseList(html, this.site);
        return {
            list: list,
            page: page,
            pagecount: list.length || page > 1 ? parsePageCount(html) : 1,
            limit: PAGE_SIZE,
        };
    }

    async resolveSources(detailHtml, detailUrl) {
        const blocks = parseMvarr(detailHtml);
        for (const block of blocks) {
            try {
                const token = decryptToken(detailHtml, block.token);
                if (!token) continue;
                const playerUrl = absoluteUrl(block.prefix, this.site) + token;
                const playerHtml = await this.fetchHtml(playerUrl, detailUrl);
                if (!playerHtml) continue;
                const sources = parseVideoSources(playerHtml);
                if (sources.length) return sources;
            } catch (error) {
                // 某个清晰度线路失败时继续尝试下一个。
            }
        }

        // 兜底：少数页面可能直接暴露 m3u8 或 video 标签。
        const fallback = parseVideoSources(detailHtml);
        if (fallback.length) return fallback;
        const videoMatch = /<video[^>]*\bsrc\s*=\s*["']([^"']+)["']/i.exec(detailHtml);
        if (videoMatch) return [{ url: absoluteUrl(videoMatch[1], this.site), size: 0 }];
        return [];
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

                const sources = await this.resolveSources(html, detailUrl);
                if (!sources.length) continue;

                detail.vod_play_from = "18AV";
                detail.vod_play_url = buildPlayUrl(sources);
                list.push(detail);
            } catch (error) {
                // 单个详情失败不阻断其他条目，但需保留原因。
                lastError = error;
            }
        }
        if (!list.length) {
            const reason = lastError && (lastError.message || lastError);
            return { list: [], msg: reason ? "详情或播放地址获取失败：" + reason : "详情或播放地址获取失败（解析为空）" };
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
                "User-Agent": this.ua || UA,
                "Referer": this.site + "/",
                "Origin": this.site,
            },
        };
    }
}
