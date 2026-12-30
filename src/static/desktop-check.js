// Executed by the packaged --smoke-test only, with network and discovery off.
(async () => {
    const version = navigator.userAgent.match(/LocaPort\/(\d+\.\d+\.\d+)/)?.[1];
    if (!version || !element('about-button').textContent.endsWith('v' + version) ||
        !document.querySelector('.credits').textContent.includes('LocaPort ' + version)) {
        throw new Error('The window does not show the packaged version.');
    }
    if (!map || !map.getSize().x || !document.querySelector('.leaflet-map-pane') ||
        !element('connect') || !document.querySelector('.panel') ||
        !window.countryCoder || typeof parseFile !== 'function' ||
        typeof initializeFuel !== 'function' || typeof initializeUnits !== 'function' ||
        typeof lookup !== 'function' || !element('place-dialog') ||
        getComputedStyle(document.querySelector('.panel')).position === 'static') {
        throw new Error('The bundled map workspace did not initialize.');
    }
    const resources = {
        '/static/mark.svg': '<svg', '/static/icons.svg': 'id="pin"',
        '/static/stations.csv': 'country,station,lat,lon',
        '/static/vendor/country-coder/LICENSE.md': 'ISC License',
        '/static/vendor/saxes/LICENSE': 'The ISC License',
        '/static/vendor/saxes/xmlchars-LICENSE.txt': 'contributors to xmlchars',
        '/static/vendor/leaflet/LICENSE': 'BSD 2-Clause',
        '/faq': 'enable-developer-mode-on-iphone', '/credits': 'davesc63',
        '/license': 'GNU GENERAL PUBLIC LICENSE'
    };
    for (const [url, marker] of Object.entries(resources)) {
        const response = await fetch(url);
        if (!requestSucceeded(response) || !(await response.text()).includes(marker)) {
            throw new Error('Missing packaged resource ' + url);
        }
    }
    const invalid = await fetch('/set_location', {
        method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{}'
    });
    if (invalid.headers.get('X-LocaPort-Status') !== '400') throw new Error('Missing error status');
    element('exit').click();
    element('confirm-exit').click();
})().catch(error => console.error(error.message));
