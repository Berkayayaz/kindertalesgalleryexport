// Walks the Kindertales gallery by clicking #gallery_right and, for EACH item
// as it is discovered, immediately asks Python to download it BEFORE advancing
// to the next. This is critical: the CDN URLs are short-lived, so a URL must be
// fetched the instant it appears (deferring downloads until the end = expired links).
//
// Python exposes window.downloadItem(url, filename) -> true|false via Playwright's
// expose_function. We await it so the download finishes before we click "next".
// We return a summary {downloaded, skipped, failed, total} at the end.
(async () => {
    const downloaded = [];
    const skipped = [];
    const failed = [];
    const globalDateCounters = {};
    let firstUrlBase = null;
    let previousUrlBase = null; // detects when the DOM actually updates

    // 1. visible video source -> 2. visible video anchor -> 3. large visible image
    function getActiveMedia() {
        const sources = Array.from(document.querySelectorAll('source[src*="duploservices"], video[src*="duploservices"]'));
        for (let src of sources) {
            if (src.offsetParent !== null || src.closest('[style*="display: block"]')) {
                return src.src;
            }
        }
        const anchors = Array.from(document.querySelectorAll('a.html5lightbox[href*="duploservices"], a[href*=".mp4"]'));
        for (let a of anchors) {
            if (a.offsetParent !== null || a.closest('[style*="display: block"]')) {
                return a.href;
            }
        }
        const images = Array.from(document.querySelectorAll('img[src*="duploservices"]'));
        for (let img of images) {
            if (img.offsetParent !== null && img.getBoundingClientRect().width > 100) {
                return img.src;
            }
        }
        return null;
    }

    while (true) {
        const nextButton = document.querySelector('#gallery_right');
        const dateDiv = document.querySelector('#gallery_center');
        if (!nextButton) break;

        let currentUrl = null;
        let waitTime = 0;
        const maxWait = 15000;

        // SMART WAIT: loop until on-screen media is definitively new
        while (waitTime < maxWait) {
            currentUrl = getActiveMedia();
            const currentBase = currentUrl ? currentUrl.split('?')[0] : null;
            if (currentUrl && currentBase !== previousUrlBase) break;
            await new Promise(resolve => setTimeout(resolve, 500));
            waitTime += 500;
        }

        if (!currentUrl || (currentUrl.split('?')[0] === previousUrlBase)) break;

        const baseUrl = currentUrl.split('?')[0];
        previousUrlBase = baseUrl;

        if (!firstUrlBase) {
            firstUrlBase = baseUrl;
        } else if (baseUrl === firstUrlBase) {
            break; // looped back to the very first item
        }

        let extension = 'jpg';
        if (currentUrl.includes('response-content-type=video%2Fmp4') || currentUrl.includes('video/mp4') || currentUrl.includes('.mp4')) {
            extension = 'mp4';
        } else if (currentUrl.includes('response-content-type=image%2Fpng') || currentUrl.includes('.png')) {
            extension = 'png';
        }

        let formattedDate = "UNKNOWN_DATE";
        if (dateDiv && dateDiv.innerText) {
            const dateMatch = dateDiv.innerText.match(/(\d{2})\/(\d{2})\/(\d{2})/);
            if (dateMatch) formattedDate = `20${dateMatch[3]}${dateMatch[1]}${dateMatch[2]}`;
        }

        globalDateCounters[formattedDate] = (globalDateCounters[formattedDate] || 0) + 1;
        const filename = `${formattedDate}-${globalDateCounters[formattedDate]}.${extension}`;

        // DOWNLOAD IMMEDIATELY, before advancing. await keeps us here until
        // Python has saved the file (or given up), so the URL is still fresh.
        try {
            const ok = await window.downloadItem(currentUrl, filename);
            if (ok === 'skipped') skipped.push(filename);
            else if (ok === true || ok === 'ok') downloaded.push(filename);
            else failed.push(filename);
        } catch (e) {
            failed.push(filename);
        }

        nextButton.click();
    }
    return {
        downloaded: downloaded.length,
        skipped: skipped.length,
        failed: failed.length,
        total: downloaded.length + skipped.length + failed.length,
    };
})()
