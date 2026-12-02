/**
 * script.js
 * 处理前端表单解析、结果渲染、本地直下/混流下载以及赞赏弹窗交互
 */

document.addEventListener('DOMContentLoaded', () => {
    const urlInput = document.getElementById('video-url');
    const form = document.getElementById('download-form');
    const extractBtn = document.getElementById('extract-btn');
    const btnText = extractBtn.querySelector('span');
    const arrowIcon = extractBtn.querySelector('.arrow-icon');
    const spinner = extractBtn.querySelector('.spinner');

    const resultContainer = document.getElementById('result-container');
    const errorMessage = document.getElementById('error-message');

    // 赞赏弹窗交互逻辑
    const donateBtn = document.getElementById('donate-btn');
    const modalOverlay = document.getElementById('donate-modal-overlay');
    const closeModalBtn = document.getElementById('close-modal-btn');
    const copyWalletBtn = document.getElementById('copy-wallet-btn');
    const walletAddressEl = document.getElementById('wallet-address');

    if (donateBtn && modalOverlay && closeModalBtn && copyWalletBtn && walletAddressEl) {
        const walletAddress = walletAddressEl.textContent.trim();
        const closeDonateModal = () => {
            modalOverlay.classList.remove('active');
            copyWalletBtn.textContent = 'Copy Address';
        };

        donateBtn.addEventListener('click', () => modalOverlay.classList.add('active'));
        closeModalBtn.addEventListener('click', closeDonateModal);
        modalOverlay.addEventListener('click', (e) => {
            if (e.target === modalOverlay) closeDonateModal();
        });
        copyWalletBtn.addEventListener('click', () => {
            navigator.clipboard?.writeText(walletAddress).then(() => {
                copyWalletBtn.textContent = 'Copied!';
                setTimeout(() => {
                    copyWalletBtn.textContent = 'Copy Address';
                }, 2000);
            });
        });
    }

    urlInput.addEventListener('focus', () => {
        resultContainer.hidden = true;
        errorMessage.hidden = true;
    });

    form.addEventListener('submit', async (e) => {
        e.preventDefault();

        const url = urlInput.value.trim();
        if (!url) return;

        setLoadingState(true);
        resultContainer.hidden = true;
        errorMessage.hidden = true;

        try {
            const response = await fetch('/api/extract', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ url })
            });

            const data = await response.json();
            if (!response.ok || !data.success) {
                throw new Error(data.detail || data.error || 'Failed to extract video information.');
            }
            renderResult(data, url);
        } catch (error) {
            showError(error.message);
        } finally {
            setLoadingState(false);
        }
    });

    function sanitizeFilename(name) {
        return (name || 'video')
            .replace(/[\\/:*?"<>|\r\n]+/g, '_')
            .trim()
            .slice(0, 80) || 'video';
    }

    function renderResult(data, origUrl) {
        const titleText = data.title || 'Video';
        document.getElementById('video-title').textContent = titleText;

        const thumbnailEl = document.getElementById('video-thumbnail');
        const fallbackGradient = 'linear-gradient(135deg, rgba(30, 30, 40, 1) 0%, rgba(15, 15, 20, 1) 100%)';
        thumbnailEl.style.backgroundImage = fallbackGradient;

        if (data.thumbnail && data.thumbnail.trim() !== '') {
            const needsProxy = ['facebook', 'instagram'].includes(data.platform);
            const proxyUrl = `/api/proxy_image?url=${encodeURIComponent(data.thumbnail)}`;
            const urlsToTry = needsProxy ? [proxyUrl, data.thumbnail] : [data.thumbnail, proxyUrl];

            const tryLoadThumb = (urls, index) => {
                if (index >= urls.length) return;
                const img = new Image();
                img.onload = () => {
                    thumbnailEl.style.backgroundImage = `url('${urls[index]}'), ${fallbackGradient}`;
                };
                img.onerror = () => tryLoadThumb(urls, index + 1);
                img.src = urls[index];
            };
            tryLoadThumb(urlsToTry, 0);
        }

        const formatsList = document.getElementById('formats-list');
        formatsList.innerHTML = '';

        if (!data.formats || data.formats.length === 0) {
            showError('No downloadable formats found for this video.');
            return;
        }

        const baseFilename = sanitizeFilename(titleText);
        data.formats.forEach((fmt) => {
            const card = document.createElement('div');
            card.className = 'format-card';

            const info = document.createElement('div');
            info.className = 'format-info';

            const resSpan = document.createElement('span');
            resSpan.className = 'resolution';
            resSpan.textContent = fmt.resolution;

            const badges = document.createElement('div');
            badges.className = 'badges';

            const extBadge = document.createElement('span');
            extBadge.className = 'badge';
            extBadge.textContent = (fmt.ext || 'mp4').toUpperCase();

            const audioBadge = document.createElement('span');
            audioBadge.className = fmt.has_audio ? 'badge audio' : 'badge no-audio';
            audioBadge.textContent = fmt.has_audio ? 'Audio' : 'No Audio';

            badges.append(extBadge, audioBadge);
            info.append(resSpan, badges);

            const dlBtn = document.createElement('button');
            dlBtn.type = 'button';
            dlBtn.className = 'download-link';
            dlBtn.textContent = 'Download';
            dlBtn.addEventListener('click', () => startDownload(fmt, origUrl, baseFilename, dlBtn));

            card.append(info, dlBtn);
            formatsList.appendChild(card);
        });

        resultContainer.hidden = false;
    }

    function setLoadingState(isLoading) {
        extractBtn.disabled = isLoading;
        btnText.hidden = isLoading;
        if (arrowIcon) arrowIcon.style.display = isLoading ? 'none' : 'block';
        spinner.hidden = !isLoading;
    }

    function showError(msg) {
        errorMessage.textContent = msg;
        errorMessage.hidden = false;
    }

    async function readError(response) {
        try {
            const data = await response.json();
            return data.detail || data.error || 'Download failed.';
        } catch {
            return 'Download failed.';
        }
    }

    async function startDownload(fmt, origUrl, baseFilename, btnElement) {
        const originalText = btnElement.textContent;
        const ext = fmt.ext || 'mp4';

        btnElement.disabled = true;
        btnElement.textContent = 'Downloading...';
        try {
            let apiEndpoint = `/api/download?url=${encodeURIComponent(fmt.url || '')}&ext=${encodeURIComponent(ext)}`;
            if (fmt.needs_merge) {
                const params = new URLSearchParams({
                    url: origUrl,
                    format_id: fmt.format_id || 'best',
                });
                if (fmt.url) params.set('video_url', fmt.url);
                if (fmt.audio_url) params.set('audio_url', fmt.audio_url);
                apiEndpoint = `/api/download_merged?${params.toString()}`;
            }

            const response = await fetch(apiEndpoint);
            if (!response.ok) {
                throw new Error(await readError(response));
            }

            const blob = await response.blob();
            const objectUrl = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = objectUrl;
            a.download = `${baseFilename}.${ext}`;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(objectUrl);
        } catch (err) {
            console.warn(err);
            showError(err.message || 'Download failed.');
        } finally {
            btnElement.disabled = false;
            btnElement.textContent = originalText;
        }
    }

    // 注册 PWA Service Worker
    if ('serviceWorker' in navigator) {
        window.addEventListener('load', () => {
            navigator.serviceWorker.register('/static/service-worker.js').catch(() => {});
        });
    }
});
