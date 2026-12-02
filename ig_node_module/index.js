// -*- coding: utf-8 -*-
const axios = require('axios');
const fs = require('fs');
const path = require('path');
const net = require('net');
const https = require('https');
const child_process = require('child_process');

let SocksProxyAgent = null;
try {
    ({ SocksProxyAgent } = require('socks-proxy-agent'));
} catch (e) {}

let HttpsProxyAgent = null;
try {
    ({ HttpsProxyAgent } = require('https-proxy-agent'));
} catch (e) {}

const cookiesFile = path.join(__dirname, '..', 'cookies.txt');

/**
 * 测试 TCP 端口是否开启连通
 */
function isPortOpen(host, port, timeout = 300) {
    return new Promise((resolve) => {
        const socket = new net.Socket();
        socket.setTimeout(timeout);
        socket.once('connect', () => {
            socket.destroy();
            resolve(true);
        });
        socket.once('timeout', () => {
            socket.destroy();
            resolve(false);
        });
        socket.once('error', () => {
            socket.destroy();
            resolve(false);
        });
        try {
            socket.connect(port, host);
        } catch (e) {
            resolve(false);
        }
    });
}

/**
 * 解析代理字符串为统一对象
 */
function parseProxyString(proxyStr) {
    if (!proxyStr) return null;
    let raw = proxyStr.trim();
    if (!raw) return null;
    if (!raw.includes('://')) {
        raw = 'http://' + raw;
    }
    try {
        const u = new URL(raw);
        const protocol = u.protocol.toLowerCase();
        const host = u.hostname;
        const port = Number(u.port) || (protocol.startsWith('socks') ? 1080 : 80);
        return {
            protocol,
            host,
            port,
            rawUrl: raw
        };
    } catch (e) {
        return null;
    }
}

/**
 * 从 Windows 注册表快速查询系统代理
 */
function getWindowsRegistryProxy() {
    if (process.platform !== 'win32') return null;
    try {
        const stdout = child_process.execSync(
            'reg query "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Internet Settings"',
            { timeout: 800, encoding: 'utf-8', stdio: ['pipe', 'pipe', 'ignore'] }
        );
        const enableMatch = stdout.match(/ProxyEnable\s+REG_DWORD\s+0x([0-9a-fA-F]+)/i);
        const isEnabled = enableMatch && parseInt(enableMatch[1], 16) === 1;
        if (!isEnabled) return null;

        const serverMatch = stdout.match(/ProxyServer\s+REG_SZ\s+([^\r\n]+)/i);
        if (serverMatch && serverMatch[1]) {
            let server = serverMatch[1].trim();
            // 处理形如 "http=127.0.0.1:3067;https=127.0.0.1:3067" 或 "127.0.0.1:3067"
            if (server.includes('=')) {
                for (const part of server.split(';')) {
                    const [k, v] = part.split('=');
                    if (k && v && (k.trim() === 'https' || k.trim() === 'http')) {
                        return v.trim();
                    }
                }
            }
            return server;
        }
    } catch (e) {
        // 注册表读取超时或无权限时静默忽略
    }
    return null;
}

/**
 * 智能探测当前系统或环境中实际可用的代理
 * 若全部不可达，则优雅回退至直连模式（null）
 */
async function resolveActiveProxy() {
    if (process.env.IG_DISABLE_PROXY === '1') {
        return null;
    }

    const candidateList = [];

    // 1. 显式环境变量优先
    const envProxy = process.env.IG_PROXY_URL || process.env.HTTPS_PROXY || process.env.HTTP_PROXY || process.env.ALL_PROXY;
    if (envProxy) {
        candidateList.push(envProxy);
    }

    // 2. Windows 注册表代理
    const regProxy = getWindowsRegistryProxy();
    if (regProxy) {
        candidateList.push(regProxy);
    }

    // 3. 本地常见客户端端口及中继端口轮询
    candidateList.push(
        'http://127.0.0.1:3067',
        'http://127.0.0.1:18080',
        'http://127.0.0.1:7890',
        'http://127.0.0.1:7897',
        'socks5://127.0.0.1:10808',
        'http://127.0.0.1:10809',
        'socks5://127.0.0.1:40000'
    );

    // 4. 逐一验证端口真实连通性
    const checked = new Set();
    for (const cand of candidateList) {
        const parsed = parseProxyString(cand);
        if (!parsed) continue;
        const key = `${parsed.host}:${parsed.port}`;
        if (checked.has(key)) continue;
        checked.add(key);

        const ok = await isPortOpen(parsed.host, parsed.port, 250);
        if (ok) {
            return parsed;
        }
    }

    // 若均无可用代理，回退到直连
    return null;
}

function loadInstagramCookies() {
    // 强制 100% 匿名免登录，绝不携带任何个人 Cookie，防止触发官方账号风控或封号拦截
    return [];
}

function buildCookieHeader() {
    return '';
}

// 缓存解析好的全局活跃代理
let activeProxyInfo = null;

// ========================================================
// [Monkey Patch] instagram-url-direct 请求头增强与代理注入
// ========================================================
const originalRequest = axios.request;
axios.request = async function (config) {
    config.headers = config.headers || {};

    if (activeProxyInfo) {
        if (activeProxyInfo.protocol.startsWith('socks') && SocksProxyAgent) {
            const agent = new SocksProxyAgent(activeProxyInfo.rawUrl, { rejectUnauthorized: false });
            config.httpAgent = agent;
            config.httpsAgent = agent;
            config.proxy = false;
        } else if (activeProxyInfo.protocol.startsWith('http') && HttpsProxyAgent) {
            const agent = new HttpsProxyAgent(activeProxyInfo.rawUrl, { rejectUnauthorized: false });
            config.httpAgent = agent;
            config.httpsAgent = agent;
            config.proxy = false;
        }
    } else {
        // 直连模式，取消任何外部代理干扰并忽略自签证书异常
        config.httpsAgent = new https.Agent({ rejectUnauthorized: false });
        config.proxy = false;
    }

    const defaultHeaders = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36',
        'Sec-Fetch-Mode': 'cors',
        'Sec-Fetch-Site': 'same-origin',
        'X-Requested-With': 'XMLHttpRequest',
        'Accept-Language': 'en-US,en;q=0.9'
    };
    for (const [key, val] of Object.entries(defaultHeaders)) {
        if (!config.headers[key]) config.headers[key] = val;
    }

    // 核心修复：把 X-CSRFToken 镜像到 Cookie 中
    let currentCookie = config.headers['Cookie'] || '';
    const fileCookie = buildCookieHeader();
    if (fileCookie) {
        currentCookie = currentCookie ? `${currentCookie}; ${fileCookie}` : fileCookie;
    }
    if (config.headers['X-CSRFToken']) {
        const token = config.headers['X-CSRFToken'];
        if (!currentCookie.includes('csrftoken=')) {
            currentCookie += `csrftoken=${token}; `;
        }
    }
    if (!currentCookie.includes('ig_did')) currentCookie += 'ig_did=4F658E2E-7B93-4B07-B654-7B0909A67C41; ';
    if (!currentCookie.includes('ig_nrcb')) currentCookie += 'ig_nrcb=1; ';
    if (!currentCookie.includes('mid')) currentCookie += 'mid=Z_a_ZQAALAA123; ';
    config.headers['Cookie'] = currentCookie.trim();

    return originalRequest.apply(this, arguments);
};

// 必须在 Axios 被 Patch 后再加载
const ig = require('instagram-url-direct');

// ========================================================
// 通道 A：instagram-url-direct (GraphQL，极速通道)
// ========================================================
async function extractViaGraphQL(url) {
    // 25 秒超时保护，兼容中继或跨境慢链路；失败后无缝切换到无头浏览器降级通道
    const timeoutPromise = new Promise((_, reject) => setTimeout(() => reject(new Error('GraphQL 响应超时')), 25000));
    const requestPromise = ig.instagramGetUrl(url, { retries: 0, delay: 0 });
    return await Promise.race([requestPromise, timeoutPromise]);
}

// ========================================================
// 通道 B：Puppeteer 无头浏览器 (慢但 100% 可靠的降级兜底)
// ========================================================
async function extractViaPuppeteer(url) {
    const chromePaths = [
        process.env.PUPPETEER_EXECUTABLE_PATH,
        'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
        'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
        'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
        'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
        '/usr/bin/google-chrome',
        '/usr/bin/chromium-browser',
        '/usr/bin/chromium',
    ];
    let chromePath = null;
    for (const p of chromePaths) {
        if (p && fs.existsSync(p)) { chromePath = p; break; }
    }
    if (!chromePath) {
        try {
            const puppeteerPackage = require('puppeteer');
            const bundledChromePath = puppeteerPackage.executablePath();
            if (bundledChromePath && fs.existsSync(bundledChromePath)) {
                chromePath = bundledChromePath;
            }
        } catch (e) {}
    }
    if (!chromePath) {
        throw new Error('未检测到可用的 Chrome/Edge 浏览器，无法启用 Puppeteer 降级渲染通道');
    }

    const puppeteer = require('puppeteer');
    const launchArgs = [
        '--no-sandbox',
        '--disable-setuid-sandbox',
        '--disable-gpu',
        '--disable-dev-shm-usage',
        '--ignore-certificate-errors',
    ];

    // 智能挂载代理到 Chromium
    if (activeProxyInfo) {
        let proxyArg = '';
        if (activeProxyInfo.protocol.startsWith('socks')) {
            // Chrome 不识别 socks5h://，必须规范化为 socks5://
            proxyArg = `socks5://${activeProxyInfo.host}:${activeProxyInfo.port}`;
        } else {
            proxyArg = `http://${activeProxyInfo.host}:${activeProxyInfo.port}`;
        }
        launchArgs.push(`--proxy-server=${proxyArg}`);
    }

    const browser = await puppeteer.launch({
        headless: 'new',
        executablePath: chromePath,
        ignoreHTTPSErrors: true,
        args: launchArgs
    });

    try {
        const page = await browser.newPage();
        const cookies = loadInstagramCookies();
        if (cookies.length > 0) {
            await page.setCookie(...cookies);
        }

        // 核心加速：屏蔽字体与无关外部图片加载，大幅降低带宽消耗与网络渲染耗时
        await page.setRequestInterception(true);
        page.on('request', (req) => {
            const rt = req.resourceType();
            const rurl = req.url();
            if (rt === 'font' || (rt === 'image' && !rurl.includes('cdninstagram.com'))) {
                req.abort();
            } else {
                req.continue();
            }
        });

        await page.setUserAgent('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36');
        await page.setViewport({ width: 1280, height: 720 });

        let videoUrl = null;
        let audioUrl = null;
        let thumbnailUrl = null;

        function inspectStreamType(respUrl, contentType) {
            let isAudio = false;
            let isVideo = false;

            const urlLower = respUrl.toLowerCase();
            const ct = (contentType || '').toLowerCase();

            // 严禁任何图片（头像、缩略图等）被误判为视频或音频！
            if (urlLower.includes('.jpg') || urlLower.includes('.jpeg') || urlLower.includes('.png') || urlLower.includes('.webp') || ct.startsWith('image/')) {
                return { isAudio: false, isVideo: false };
            }

            try {
                const u = new URL(respUrl);
                const efg = u.searchParams.get('efg');
                if (efg) {
                    const decoded = Buffer.from(efg, 'base64').toString('utf-8');
                    if (decoded.includes('profile_pic') || decoded.includes('image')) {
                        return { isAudio: false, isVideo: false };
                    }
                    if (decoded.includes('audio') || decoded.includes('heaac')) {
                        isAudio = true;
                    } else if (decoded.includes('video') || decoded.includes('dash') || decoded.includes('clips')) {
                        isVideo = true;
                    }
                }
            } catch (e) {}

            if (!isAudio && !isVideo) {
                if (ct.includes('audio') || urlLower.includes('audio')) {
                    isAudio = true;
                } else if ((ct.includes('video') || urlLower.includes('.mp4') || urlLower.includes('/v/t50.')) && !urlLower.includes('.jpg') && !urlLower.includes('.jpeg')) {
                    isVideo = true;
                }
            }
            return { isAudio, isVideo };
        }

        // 拦截网络响应精准捕获视频真实 CDN 地址（支持 MP4 分片与内部 GraphQL 原始直链）
        page.on('response', async (response) => {
            const respUrl = response.url();
            const ct = (response.headers()['content-type'] || '').toLowerCase();
            if (respUrl.includes('cdninstagram.com') || respUrl.includes('fbcdn.net')) {
                const { isAudio, isVideo } = inspectStreamType(respUrl, ct);

                if (isAudio) {
                    if (!audioUrl || audioUrl.startsWith('blob:')) {
                        audioUrl = respUrl;
                    }
                } else if (isVideo) {
                    if (!videoUrl || videoUrl.startsWith('blob:')) {
                        videoUrl = respUrl;
                    }
                }
            }
            // 拦截页面自身的 GraphQL 媒体数据，直接获取官方最高清原始视频直链
            if (respUrl.includes('/graphql/query') || respUrl.includes('/api/v1/media/')) {
                try {
                    const text = await response.text();
                    const match = text.match(/"video_url"\s*:\s*"([^"]+)"/);
                    if (match && match[1]) {
                        const directUrl = match[1].replace(/\\u0026/g, '&').replace(/\\/g, '');
                        if (directUrl.startsWith('http') && !directUrl.startsWith('blob:') && !directUrl.includes('audio')) {
                            videoUrl = directUrl;
                        }
                    }
                } catch (e) {}
            }
        });

        await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 35000 });

        // 模拟真实用户动作：鼠标移到正中央激活页面，解除 Autoplay 拦截
        await page.mouse.move(640, 360).catch(() => {});
        await page.mouse.click(640, 360).catch(() => {});

        // 主动触发视频静音自动播放（必须静音，否则会触发浏览器的 Autoplay 拒绝策略导致视频停止拉流）
        page.evaluate(() => {
            const v = document.querySelector('video');
            if (v) {
                v.muted = true;
                v.play().catch(() => {});
            }
            const playBtn = document.querySelector('svg[aria-label="Play"], button[aria-label="Play"]');
            if (playBtn) playBtn.closest('button, div')?.click();
        }).catch(() => {});

        // 极速截获轮询：每 300ms 检查一次，一旦拿到真实视频链接及配套音频链接立即提前结束渲染
        for (let i = 0; i < 50; i++) {
            if (videoUrl && !videoUrl.startsWith('blob:')) {
                if (audioUrl) break; // 视频与音频双轨均已就绪，立即秒级跳出
                if (i >= 25) break; // 超过 7.5 秒未出现独立音频流，说明可能是单轨视频，提前退出
            }

            // 在异步渲染期间持续探测视频元素，自动解除静音限制并触发播放
            if (i % 2 === 0) {
                page.evaluate(() => {
                    const v = document.querySelector('video');
                    if (v) {
                        v.muted = true;
                        v.play().catch(() => {});
                    }
                    // 关闭可能遮挡视频的登录弹窗浮层
                    const closeSvg = document.querySelector('svg[aria-label="Close"], svg[aria-label="关闭"], [aria-label="Close"]');
                    if (closeSvg) closeSvg.closest('button, div')?.click();
                    const playBtn = document.querySelector('svg[aria-label="Play"], button[aria-label="Play"]');
                    if (playBtn) playBtn.closest('button, div')?.click();
                }).catch(() => {});
            }

            await new Promise(resolve => setTimeout(resolve, 300));
        }

        // 从 DOM 或 meta 标签中提取候选链接（彻底排除无法外部下载的 blob: 协议与纯图片）
        if (!videoUrl || videoUrl.startsWith('blob:')) {
            try {
                await page.waitForSelector('video, meta[property="og:video"], meta[property="og:video:url"]', { timeout: 8000 });
                const videoData = await page.evaluate(() => {
                    const video = document.querySelector('video');
                    const videoMeta = document.querySelector('meta[property="og:video"], meta[property="og:video:url"], meta[property="og:video:secure_url"]');
                    const imageMeta = document.querySelector('meta[property="og:image"]');
                    
                    let foundSrc = null;
                    if (videoMeta && videoMeta.getAttribute('content')) {
                        foundSrc = videoMeta.getAttribute('content');
                    } else if (video && video.src && !video.src.startsWith('blob:')) {
                        foundSrc = video.src;
                    } else if (video && video.currentSrc && !video.currentSrc.startsWith('blob:')) {
                        foundSrc = video.currentSrc;
                    }

                    // 校验是否为图片扩展名
                    if (foundSrc && (foundSrc.includes('.jpg') || foundSrc.includes('.jpeg') || foundSrc.includes('.png') || foundSrc.includes('.webp'))) {
                        foundSrc = null;
                    }

                    return {
                        src: foundSrc,
                        poster: (video && video.poster) || (imageMeta && imageMeta.getAttribute('content')) || null
                    };
                });
                if (videoData) {
                    if (videoData.src && (!videoUrl || videoUrl.startsWith('blob:'))) {
                        videoUrl = videoData.src;
                    }
                    if (videoData.poster) thumbnailUrl = videoData.poster;
                }
            } catch (e) {}
        }

        // 从 meta 标签补齐缩略图和标题
        if (!thumbnailUrl) {
            thumbnailUrl = await page.evaluate(() => {
                const meta = document.querySelector('meta[property="og:image"]');
                return meta ? meta.getAttribute('content') : null;
            });
        }
        const title = await page.evaluate(() => {
            const meta = document.querySelector('meta[property="og:title"]');
            return meta ? meta.getAttribute('content') : document.title;
        });

        // 核心清理：去除分片参数（bytestart / byteend），确保获取全量完整视频/音频文件
        const cleanVideoUrl = videoUrl ? videoUrl.replace(/([?&])bytestart=\d+(&?)/, '$1').replace(/([?&])byteend=\d+(&?)/, '$1').replace(/[?&]$/, '') : null;
        const cleanAudioUrl = audioUrl ? audioUrl.replace(/([?&])bytestart=\d+(&?)/, '$1').replace(/([?&])byteend=\d+(&?)/, '$1').replace(/[?&]$/, '') : null;

        // 核心保护：必须拥有真实的视频流，绝不允许将纯音频或图片当成视频流返回
        if (!cleanVideoUrl || cleanVideoUrl.startsWith('blob:') || cleanVideoUrl.includes('.jpg') || cleanVideoUrl.includes('.jpeg')) {
            throw new Error('未能在该 Instagram 页面中捕获到有效视频画面轨道（请检查网络或登录状态）');
        }

        return {
            results_number: 1,
            url_list: [cleanVideoUrl],
            post_info: {
                owner_username: '',
                owner_fullname: '',
                caption: title || 'Instagram Video'
            },
            media_details: [{
                type: 'video',
                url: cleanVideoUrl,
                audio_url: cleanAudioUrl || '',
                needs_merge: Boolean(cleanVideoUrl && cleanAudioUrl),
                thumbnail: thumbnailUrl || ''
            }]
        };
    } finally {
        await browser.close();
    }
}

// ========================================================
// 主函数：智能双通道解析
// ========================================================
async function main() {
    const url = process.argv[2];
    if (!url) {
        process.stderr.write("未提供 Instagram 视频链接\n");
        process.exit(1);
    }

    // 首先探测可用的活跃代理
    activeProxyInfo = await resolveActiveProxy();
    if (activeProxyInfo) {
        process.stderr.write(`[网络代理] 自动识别并使用代理: ${activeProxyInfo.protocol}//${activeProxyInfo.host}:${activeProxyInfo.port}\n`);
    } else {
        process.stderr.write(`[网络代理] 未检测到可用的本地代理端口，启用直连通道\n`);
    }

    let result = null;

    // 通道 A：首先尝试 GraphQL（极速，耗时约 1-3 秒）
    try {
        result = await extractViaGraphQL(url);
        if (result && result.url_list && result.url_list.length > 0 && result.url_list[0]) {
            console.log(JSON.stringify(result, null, 2));
            process.exit(0);
        }
    } catch (e) {
        process.stderr.write(`[GraphQL 通道提示: ${e.message}] 正在自动无缝切换到无头浏览器降级通道...\n`);
    }

    // 通道 B：Puppeteer 真实浏览器内核降级
    try {
        result = await extractViaPuppeteer(url);
        console.log(JSON.stringify(result, null, 2));
        process.exit(0);
    } catch (e) {
        process.stderr.write(`[降级通道渲染失败] ${e.message}\n`);
        process.exit(1);
    }
}

main();
