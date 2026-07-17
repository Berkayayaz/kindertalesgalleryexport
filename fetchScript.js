async function realTimeGalleryDownloadRobust() {
    const globalDateCounters = {};
    let isLooping = true;
    let firstUrlBase = null;
    let totalScraped = 0;
    let previousUrlBase = null; // Used to detect when the DOM actually updates

    console.log("Starting robust extraction. Waiting for DOM changes to prevent lag failures...");

    // Helper function to aggressively find the active media
    function getActiveMedia() {
        // 1. Prioritize ANY visible video or video source
        const sources = Array.from(document.querySelectorAll('source[src*="duploservices"], video[src*="duploservices"]'));
        for (let src of sources) {
            if (src.offsetParent !== null || src.closest('[style*="display: block"]')) {
                return src.src;
            }
        }
        
        // 2. Check for ANY visible anchor links pointing to videos
        const anchors = Array.from(document.querySelectorAll('a.html5lightbox[href*="duploservices"], a[href*=".mp4"]'));
        for (let a of anchors) {
            if (a.offsetParent !== null || a.closest('[style*="display: block"]')) {
                return a.href;
            }
        }
        
        // 3. Fallback to the main visible image
        const images = Array.from(document.querySelectorAll('img[src*="duploservices"]'));
        for (let img of images) {
            // Must be visible and larger than a tiny thumbnail to avoid grabbing profile icons
            if (img.offsetParent !== null && img.getBoundingClientRect().width > 100) {
                return img.src;
            }
        }
        return null;
    }

    while (isLooping) {
        const nextButton = document.querySelector('#gallery_right');
        const dateDiv = document.querySelector('#gallery_center');

        if (!nextButton) {
            console.error("End of gallery or couldn't find the next arrow.");
            break;
        }

        let currentUrl = null;
        let waitTime = 0;
        const maxWait = 15000; // Wait up to 15 seconds for a slow network to load the next photo

        // SMART WAIT: Loop until the media on screen is definitively different from the last one
        while (waitTime < maxWait) {
            currentUrl = getActiveMedia();
            let currentBase = currentUrl ? currentUrl.split('?')[0] : null;

            if (currentUrl && currentBase !== previousUrlBase) {
                break; // The DOM has successfully updated to the new item!
            }

            await new Promise(resolve => setTimeout(resolve, 500));
            waitTime += 500;
        }

        // If it still hasn't changed after 15 seconds, we assume the gallery hit a hard end
        if (!currentUrl || (currentUrl.split('?')[0] === previousUrlBase)) {
            console.log("Gallery didn't change after 15 seconds. Assuming we reached the end.");
            break;
        }

        const baseUrl = currentUrl.split('?')[0];
        previousUrlBase = baseUrl; // Lock this in for the next loop's comparison

        // Stop if we complete a massive loop back to the VERY first image
        if (!firstUrlBase) {
            firstUrlBase = baseUrl;
        } else if (baseUrl === firstUrlBase) {
            console.log("Looped back to the very first item. Extraction complete.");
            break; 
        }
        
        // Parse File Extension
        let extension = 'jpg'; 
        if (currentUrl.includes('response-content-type=video%2Fmp4') || currentUrl.includes('video/mp4') || currentUrl.includes('.mp4')) {
            extension = 'mp4';
        } else if (currentUrl.includes('response-content-type=image%2Fpng') || currentUrl.includes('.png')) {
            extension = 'png';
        }

        // Parse Date
        let formattedDate = "UNKNOWN_DATE";
        if (dateDiv && dateDiv.innerText) {
            const dateMatch = dateDiv.innerText.match(/(\d{2})\/(\d{2})\/(\d{2})/);
            if (dateMatch) {
                formattedDate = `20${dateMatch[3]}${dateMatch[1]}${dateMatch[2]}`; 
            }
        }

        globalDateCounters[formattedDate] = (globalDateCounters[formattedDate] || 0) + 1;
        const filename = `${formattedDate}-${globalDateCounters[formattedDate]}.${extension}`;
        totalScraped++;

        console.log(`[${totalScraped}] Sending to Python: ${filename}...`);

        // Send to Python server instantly
        try {
            const response = await fetch('http://localhost:8000', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ url: currentUrl, filename: filename })
            });

            if (!response.ok) {
                console.error(`Local Python server failed to save ${filename}`);
            }
        } catch (error) {
            console.error("Could not connect to the Python script. Is server.py still running?");
            break;
        }

        // Trigger the next load
        nextButton.click();
    }

    console.log(`\n--- ALL FINISHED. Total items downloaded: ${totalScraped} ---`);
}

realTimeGalleryDownloadRobust();