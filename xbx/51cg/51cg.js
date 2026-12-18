// FongMi / OK影视 / 影视仓 QuickJS Spider
// 目标站点：https://51cg1.com/
// 站点为 Mirages 主题的 HTML 内容站：列表/分类/搜索/详情均为服务端页面。
// 播放地址为 /hls/<id>/index.m3u8，需要先调用 /api/sign?k=hls:<id> 取得 e/s 参数。
// 本文件只解析站点公开页面，不绕过登录、付费或版权保护。

import { Spider, htmlQuery, proxyUrl } from "catvod";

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


// ---------- AES-128-CBC（封面图加密；key/iv 取自站点 image.*.min.js） ----------
const IMG_KEY = "f5d965df75336270";
const IMG_IV = "97b60394abc2fbe1";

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

function asciiBytes(value) {
    const output = [];
    for (let i = 0; i < String(value).length; i++) output.push(String(value).charCodeAt(i) & 255);
    return output;
}

function toUint8(value) {
    if (!value) return new Uint8Array(0);
    if (typeof value === "string") return new Uint8Array(asciiBytes(value));
    if (value instanceof Uint8Array) return value;
    if (Array.isArray(value)) return new Uint8Array(value.map(function (item) { return item & 255; }));
    return new Uint8Array(value);
}

function sniffImageMime(bytes) {
    if (bytes.length > 2 && bytes[0] === 0xFF && bytes[1] === 0xD8) return "image/jpeg";
    if (bytes.length > 7 && bytes[0] === 0x89 && bytes[1] === 0x50 && bytes[2] === 0x4E && bytes[3] === 0x47) return "image/png";
    if (bytes.length > 2 && bytes[0] === 0x47 && bytes[1] === 0x49 && bytes[2] === 0x46) return "image/gif";
    if (bytes.length > 11 && bytes[8] === 0x57 && bytes[9] === 0x45 && bytes[10] === 0x42 && bytes[11] === 0x50) return "image/webp";
    return "";
}

// ---------- T-table 快速 AES-CBC（crypto.subtle 不可用时的兜底） ----------
const AES_TD0 = new Uint32Array(256);
const AES_TD1 = new Uint32Array(256);
const AES_TD2 = new Uint32Array(256);
const AES_TD3 = new Uint32Array(256);
for (let i = 0; i < 256; i++) {
    const sv = INV_SBOX[i];
    const a = gmul(sv, 0x0e), b = gmul(sv, 0x09), c = gmul(sv, 0x0d), d = gmul(sv, 0x0b);
    AES_TD0[i] = ((a << 24) | (b << 16) | (c << 8) | d) >>> 0;
    AES_TD1[i] = ((d << 24) | (a << 16) | (b << 8) | c) >>> 0;
    AES_TD2[i] = ((c << 24) | (d << 16) | (a << 8) | b) >>> 0;
    AES_TD3[i] = ((b << 24) | (c << 16) | (d << 8) | a) >>> 0;
}

function aesInvMixWord(word) {
    const a0 = (word >>> 24) & 255, a1 = (word >>> 16) & 255, a2 = (word >>> 8) & 255, a3 = word & 255;
    return (((M14[a0] ^ M11[a1] ^ M13[a2] ^ M9[a3]) << 24)
        | ((M9[a0] ^ M14[a1] ^ M11[a2] ^ M13[a3]) << 16)
        | ((M13[a0] ^ M9[a1] ^ M14[a2] ^ M11[a3]) << 8)
        | (M11[a0] ^ M13[a1] ^ M9[a2] ^ M14[a3])) >>> 0;
}

function aesCbcDecryptJs(cipher) {
    const key = asciiBytes(IMG_KEY);
    const iv = asciiBytes(IMG_IV);
    const w = keyExpansion(key);
    const dw = w.slice(0);
    for (let r = 1; r <= 9; r++) for (let c = 0; c < 4; c++) dw[4 * r + c] = aesInvMixWord(w[4 * r + c]);
    const out = new Uint8Array(cipher.length);
    let p0 = ((iv[0] << 24) | (iv[1] << 16) | (iv[2] << 8) | iv[3]) >>> 0;
    let p1 = ((iv[4] << 24) | (iv[5] << 16) | (iv[6] << 8) | iv[7]) >>> 0;
    let p2 = ((iv[8] << 24) | (iv[9] << 16) | (iv[10] << 8) | iv[11]) >>> 0;
    let p3 = ((iv[12] << 24) | (iv[13] << 16) | (iv[14] << 8) | iv[15]) >>> 0;
    for (let off = 0; off < cipher.length; off += 16) {
        const c0 = ((cipher[off] << 24) | (cipher[off + 1] << 16) | (cipher[off + 2] << 8) | cipher[off + 3]) >>> 0;
        const c1 = ((cipher[off + 4] << 24) | (cipher[off + 5] << 16) | (cipher[off + 6] << 8) | cipher[off + 7]) >>> 0;
        const c2 = ((cipher[off + 8] << 24) | (cipher[off + 9] << 16) | (cipher[off + 10] << 8) | cipher[off + 11]) >>> 0;
        const c3 = ((cipher[off + 12] << 24) | (cipher[off + 13] << 16) | (cipher[off + 14] << 8) | cipher[off + 15]) >>> 0;
        let s0 = (c0 ^ w[40]) >>> 0, s1 = (c1 ^ w[41]) >>> 0, s2 = (c2 ^ w[42]) >>> 0, s3 = (c3 ^ w[43]) >>> 0;
        for (let r = 9; r >= 1; r--) {
            const t0 = (AES_TD0[(s0 >>> 24) & 255] ^ AES_TD1[(s3 >>> 16) & 255] ^ AES_TD2[(s2 >>> 8) & 255] ^ AES_TD3[s1 & 255] ^ dw[4 * r]) >>> 0;
            const t1 = (AES_TD0[(s1 >>> 24) & 255] ^ AES_TD1[(s0 >>> 16) & 255] ^ AES_TD2[(s3 >>> 8) & 255] ^ AES_TD3[s2 & 255] ^ dw[4 * r + 1]) >>> 0;
            const t2 = (AES_TD0[(s2 >>> 24) & 255] ^ AES_TD1[(s1 >>> 16) & 255] ^ AES_TD2[(s0 >>> 8) & 255] ^ AES_TD3[s3 & 255] ^ dw[4 * r + 2]) >>> 0;
            const t3 = (AES_TD0[(s3 >>> 24) & 255] ^ AES_TD1[(s2 >>> 16) & 255] ^ AES_TD2[(s1 >>> 8) & 255] ^ AES_TD3[s0 & 255] ^ dw[4 * r + 3]) >>> 0;
            s0 = t0; s1 = t1; s2 = t2; s3 = t3;
        }
        const o0 = (((INV_SBOX[(s0 >>> 24) & 255] << 24) | (INV_SBOX[(s3 >>> 16) & 255] << 16) | (INV_SBOX[(s2 >>> 8) & 255] << 8) | INV_SBOX[s1 & 255]) ^ w[0]) >>> 0;
        const o1 = (((INV_SBOX[(s1 >>> 24) & 255] << 24) | (INV_SBOX[(s0 >>> 16) & 255] << 16) | (INV_SBOX[(s3 >>> 8) & 255] << 8) | INV_SBOX[s2 & 255]) ^ w[1]) >>> 0;
        const o2 = (((INV_SBOX[(s2 >>> 24) & 255] << 24) | (INV_SBOX[(s1 >>> 16) & 255] << 16) | (INV_SBOX[(s0 >>> 8) & 255] << 8) | INV_SBOX[s3 & 255]) ^ w[2]) >>> 0;
        const o3 = (((INV_SBOX[(s3 >>> 24) & 255] << 24) | (INV_SBOX[(s2 >>> 16) & 255] << 16) | (INV_SBOX[(s1 >>> 8) & 255] << 8) | INV_SBOX[s0 & 255]) ^ w[3]) >>> 0;
        out[off] = (o0 ^ p0) >>> 24 & 255; out[off + 1] = (o0 ^ p0) >>> 16 & 255; out[off + 2] = (o0 ^ p0) >>> 8 & 255; out[off + 3] = (o0 ^ p0) & 255;
        out[off + 4] = (o1 ^ p1) >>> 24 & 255; out[off + 5] = (o1 ^ p1) >>> 16 & 255; out[off + 6] = (o1 ^ p1) >>> 8 & 255; out[off + 7] = (o1 ^ p1) & 255;
        out[off + 8] = (o2 ^ p2) >>> 24 & 255; out[off + 9] = (o2 ^ p2) >>> 16 & 255; out[off + 10] = (o2 ^ p2) >>> 8 & 255; out[off + 11] = (o2 ^ p2) & 255;
        out[off + 12] = (o3 ^ p3) >>> 24 & 255; out[off + 13] = (o3 ^ p3) >>> 16 & 255; out[off + 14] = (o3 ^ p3) >>> 8 & 255; out[off + 15] = (o3 ^ p3) & 255;
        p0 = c0; p1 = c1; p2 = c2; p3 = c3;
    }
    let pad = out[out.length - 1];
    if (pad >= 1 && pad <= 16) return out.subarray(0, out.length - pad);
    return out;
}

async function decryptImageBytes(raw) {
    const bytes = toUint8(raw);
    if (!bytes.length) return null;
    const plainMime = sniffImageMime(bytes);
    if (plainMime) return { mime: plainMime, bytes: bytes }; // 未加密时原样返回
    if (bytes.length % 16 !== 0) return null;
    let plain = null;
    try {
        if (typeof crypto !== "undefined" && crypto && crypto.subtle && crypto.subtle.decrypt) {
            const key = await crypto.subtle.importKey("raw", new Uint8Array(asciiBytes(IMG_KEY)), { name: "AES-CBC" }, false, ["decrypt"]);
            const buf = await crypto.subtle.decrypt({ name: "AES-CBC", iv: new Uint8Array(asciiBytes(IMG_IV)) }, key, bytes);
            plain = new Uint8Array(buf);
        }
    } catch (error) {
        plain = null;
    }
    if (!plain) plain = aesCbcDecryptJs(bytes);
    const mime = sniffImageMime(plain);
    if (!mime) return null;
    return { mime: mime, bytes: plain };
}

const PIC_CACHE = {};
let PIC_CACHE_COUNT = 0;
function rememberPic(url, item) {
    if (PIC_CACHE_COUNT >= 24) {
        for (const key in PIC_CACHE) delete PIC_CACHE[key];
        PIC_CACHE_COUNT = 0;
    }
    PIC_CACHE[url] = item;
    PIC_CACHE_COUNT++;
}

function proxiedImage(raw) {
    const url = clean(raw);
    if (!url) return "";
    if (!/^https?:\/\//i.test(url)) return url;
    if (!/^https?:\/\/pic\./i.test(url)) return url; // 非 pic.* 的图未加密，直接给原地址
    try {
        return proxyUrl({ url: url });
    } catch (error) {
        return url;
    }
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
        const pic = proxiedImage(absoluteUrl(row.pic || row.picBg || row.picBg2, site));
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
            const poster = proxiedImage(absoluteUrl(videoRow.poster, this.site) || fallbackPoster(html));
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

    async proxy(params) {
        const target = clean(params && params.url);
        if (!/^https?:\/\//i.test(target)) return [404, "text/plain", ""];
        if (PIC_CACHE[target]) return [200, PIC_CACHE[target].mime, PIC_CACHE[target].bytes];
        try {
            const response = await this.net.req(target, {
                headers: { "User-Agent": UA, "Referer": this.activeSite + "/" },
                timeout: REQUEST_TIMEOUT,
                callTimeout: REQUEST_TIMEOUT + 15000,
                buffer: 3,
            });
            if (response.error) return [502, "text/plain", ""];
            const code = Number(response.code) || 0;
            if (code < 200 || code >= 300) return [code || 502, "text/plain", ""];
            const decoded = await decryptImageBytes(response.content);
            if (!decoded) return [502, "text/plain", ""];
            if (decoded.bytes.length <= 1500000) rememberPic(target, decoded);
            return [200, decoded.mime, decoded.bytes];
        } catch (error) {
            return [502, "text/plain", ""];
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
