// LocaPort map and search. Only fixed provider URLs and markup go to Leaflet.
'use strict';

let map, marker, tiles, noteTimer, tileTimer;
let searchRequest;
let selectedAddress;
let worldView = false;
const osm = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';
const stadia = '&copy; <a href="https://stadiamaps.com/">Stadia Maps</a> ' +
    '&copy; <a href="https://openmaptiles.org/">OpenMapTiles</a> ' + osm;
const layers = {
    'OpenStreetMap': ['https://tile.openstreetmap.org/{z}/{x}/{y}.png', osm],
    'Humanitarian': ['https://{s}.tile.openstreetmap.fr/hot/{z}/{x}/{y}.png', osm + ' · HOT, OSM France'],
    'Public transport': ['https://tileserver.memomaps.de/tilegen/{z}/{x}/{y}.png', osm + ' · memomaps.de', 18],
    'Satellite': ['https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', 'Esri, Maxar, Earthstar Geographics, GIS User Community'],
    'World streets': ['https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}', 'Esri, DeLorme, NAVTEQ, USGS, Intermap, GIS User Community'],
    'Topographic': ['https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}', 'Esri, DeLorme, USGS, FAO, NOAA, GIS User Community']
};
for (const [name, style] of Object.entries({
    'Stadia Bright': 'osm_bright', 'Alidade Smooth': 'alidade_smooth',
    'Alidade Dark': 'alidade_smooth_dark', 'Alidade Satellite': 'alidade_satellite',
    'Outdoors': 'outdoors', 'Stamen Toner': 'stamen_toner',
    'Stamen Watercolor': 'stamen_watercolor', 'Stamen Terrain': 'stamen_terrain'
})) {
    const watercolor = style === 'stamen_watercolor';
    layers[name] = ['https://tiles.stadiamaps.com/tiles/' + style + '/{z}/{x}/{y}' +
        (watercolor ? '.jpg' : '{r}.png'), stadia + (style.startsWith('stamen') ? ' · Stamen Design' : ''), watercolor ? 16 : 19];
}

function mapNote(text, duration = 3700) {
    clearTimeout(noteTimer);
    const note = element('map-note');
    note.hidden = false;
    note.textContent = text;
    noteTimer = setTimeout(() => { note.hidden = true; }, duration);
}

function updateLayer() {
    const styles = element('layer');
    const automatic = document.documentElement.classList.contains('dark') ? 'Alidade Dark' : 'Stadia Bright';
    styles.options[0].textContent = 'Auto · ' + automatic;
    const name = styles.value === 'auto' ? automatic : styles.value;
    const [url, attribution, maxZoom = 19] = layers[name];
    if (tiles?.options.styleName === name) return;
    clearTimeout(tileTimer);
    if (tiles) tiles.remove();
    // Use the selected provider at every zoom, including the world view.
    // Leaflet wraps tile columns at the date line on wide screens.
    const layer = L.tileLayer(url, {
        styleName: name, maxZoom, attribution, minNativeZoom: name === 'Stamen Watercolor' ? 1 : 0
    });
    tiles = layer;
    // Check each viewport independently. A previously successful tile
    // must not hide a failure on the next pan or zoom.
    function unavailable() {
        if (layer !== tiles || !map) return;
        if (name === 'OpenStreetMap') {
            mapNote('Map tiles unavailable. Check your connection or choose another layer.', 9000);
            return;
        }
        styles.value = 'OpenStreetMap';
        updateLayer();
        mapNote(name + ' unavailable. Switched to OpenStreetMap. Choose Auto to retry.', 6500);
    }
    let loaded = 0, failed = 0;
    layer.on('loading', () => {
        loaded = failed = 0;
        clearTimeout(tileTimer);
        tileTimer = setTimeout(() => { if (!loaded) unavailable(); }, 10000);
    });
    layer.on('tileload', () => { loaded++; });
    layer.on('tileerror', () => { failed++; });
    layer.on('load', () => {
        if (layer !== tiles) return;
        clearTimeout(tileTimer);
        // Let Leaflet finish dispatching its own events before switching.
        if (failed && !loaded) queueMicrotask(unavailable);
    });
    layer.on('remove', () => clearTimeout(tileTimer));
    map.setMaxZoom(maxZoom);
    layer.addTo(map);
}

// Keep the selected point in the visible area beside the floating panel.
function mapOffset() {
    if (window.innerWidth <= 830) return 0;
    return document.querySelector('.panel').getBoundingClientRect().right;
}

function viewportCenter() {
    return map.getSize().divideBy(2).add([mapOffset() / 2, 0]);
}

function visibleCenter() {
    return map.containerPointToLatLng(viewportCenter()).wrap();
}

// The same tiles can appear on either side of the date line. Keep pins and
// waypoints in the canonical world without moving the place under the cursor.
function mapPosition(latlng) {
    if (Math.abs(latlng.lng) <= 180) return latlng;
    const point = latlng.wrap();
    map.panBy([map.project(point).x - map.project(latlng).x, 0], {animate: false});
    return point;
}

function centerPoint(point, zoom = map.getZoom()) {
    const center = map.project(point, zoom).subtract([mapOffset() / 2, 0]);
    map.setView(map.unproject(center, zoom), zoom, {animate: false});
}

// Fit all longitudes beside the panel and the full Mercator height.
function worldZoom() {
    const size = map.getSize();
    return Math.log2(Math.min(size.x - mapOffset(), size.y) / 256);
}

function showWorld() {
    centerPoint([0, 0], worldZoom());
    worldView = true;
}

function fitRoute() {
    if (!map || !track.length) return;
    map.fitBounds(track, {paddingTopLeft: [mapOffset() + 42, 88], paddingBottomRight: [80, 48], maxZoom: 16, animate: false});
    useLocationUnits(...track[0]);
}

function clearMarker() {
    selectedAddress = null;
    marker?.remove();
    marker = null;
    element('crosshair').hidden = !map || drawing;
    if (map && !element('coordinates').value.trim() && !drawing) {
        const search = element('place');
        if (search.value === search.dataset.match) search.value = '';
        showWorld();
    }
}

function selectPoint(lat, lng, center = false, address = null) {
    if (!validPoint(lat, lng)) return;
    cancelSearch();
    const search = element('place');
    if (search.value === search.dataset.match) search.value = '';
    const point = [lat, lng];
    setCoordinates(lat.toFixed(6), lng.toFixed(6));
    const input = element('coordinates');
    input.dataset.match = input.value;
    selectedAddress = address && {lat: +lat.toFixed(6), lng: +lng.toFixed(6), address};
    useLocationUnits(lat, lng);
    if (!map) return;
    element('crosshair').hidden = true;
    if (!marker) {
        const icon = L.divIcon({
            className: 'pin-wrapper', html: '<div class="point-pin"></div>',
            iconSize: [34, 40], iconAnchor: [17, 38]
        });
        marker = L.marker(point, {
            draggable: true, icon, title: 'Drag to move. Right-click to save.'
        }).addTo(map);
        marker.on('dblclick', event => zoomAt(event.containerPoint, event.originalEvent.shiftKey));
        marker.on('dragend', () => {
            const pos = mapPosition(marker.getLatLng());
            selectPoint(pos.lat, pos.lng);
        });
        marker.on('contextmenu', () => editPoint());
    }
    marker.setLatLng(point);
    if (center) centerPoint(point, Math.max(13, map.getZoom()));
}

let lastLookup = 0;
function cancelSearch() {
    if (!searchRequest) return;
    searchRequest.abort();
    searchRequest = null;
    searching = false;
    element('search-form').classList.remove('busy');
    element('search').disabled = false;
    updateControls();
}

// Only submit complete queries on Enter or an explicit click. Neither
// ordinary typing nor leaving an address field sends it to the geocoder.
async function lookup(query, country = '', reverse = null) {
    if (Date.now() - lastLookup < 1000) {
        mapNote('Wait a moment before searching again.');
        return;
    }
    lastLookup = Date.now();
    cancelSearch();
    const controller = new AbortController();
    searchRequest = controller;
    const timeout = setTimeout(() => controller.abort(), 10000);
    searching = true;
    element('search').disabled = true;
    element('search-form').classList.add('busy');
    updateControls();
    try {
        const url = new URL(reverse ? 'https://nominatim.openstreetmap.org/reverse' :
            'https://nominatim.openstreetmap.org/search');
        url.search = new URLSearchParams({format: 'jsonv2', addressdetails: 1});
        if (reverse) {
            url.searchParams.set('lat', reverse.lat.toFixed(3));
            url.searchParams.set('lon', reverse.lng.toFixed(3));
            url.searchParams.set('zoom', 16);
        } else {
            const zip = isPostalCode(query);
            const plusFour = /^\d{5}-\d{4}$/.test(query);
            url.searchParams.set(zip ? 'postalcode' : 'q', plusFour ? query.slice(0, 5) : query);
            url.searchParams.set('limit', zip ? 5 : 1);
            if (plusFour) country = 'US';
            if (country) url.searchParams.set('countrycodes', country.toLowerCase());
        }
        const response = await fetch(url, {
            signal: controller.signal, credentials: 'omit', redirect: 'error', cache: 'no-store'
        });
        if (!response.ok) throw new Error();
        const data = await response.json();
        // Postal codes overlap across countries. Prefer a local match
        // when supplied, without filtering out other countries.
        const local = !reverse && isPostalCode(query) && data.find(item =>
            item.address?.country_code?.toUpperCase() === roadCountry);
        const result = reverse ? data : local || data[0];
        if (searchRequest !== controller) return;
        if (!result || !String(result.lat ?? '').trim() || !String(result.lon ?? '').trim() ||
            !validPoint(+result.lat, +result.lon)) {
            mapNote('No matching place found. Try including the city and country.');
            return;
        }
        return result;
    } catch {
        if (searchRequest === controller) mapNote('Search unavailable. Enter coordinates or double-click the map.');
    } finally {
        clearTimeout(timeout);
        if (searchRequest === controller) cancelSearch();
    }
}

async function searchPoint(input) {
    const query = input.value.trim();
    if (!query) return;
    const coords = parsePoint(query);
    if (coords) {
        showView('point');
        selectPoint(coords.lat, coords.lng, true);
        return;
    }
    if (!isPostalCode(query) && !/\p{L}/u.test(query)) return mapNote('Check the latitude and longitude.');
    const result = await lookup(query);
    if (!result || input.value.trim() !== query) return;
    showView('point');
    selectPoint(+result.lat, +result.lon, true, result.address);
    const search = element('place');
    search.value = search.dataset.match = result.display_name || query;
}

function handleKeyDown(event) {
    if (event.key === 'Escape') toggleLayers(false);
    if (!marker || view !== 'point' || event.altKey || event.ctrlKey || event.metaKey ||
        event.target.closest('input, textarea, select, dialog, [contenteditable]')) return;
    const delta = {ArrowUp: [1, 0], ArrowDown: [-1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1]}[event.key];
    if (!Array.isArray(delta)) return;
    event.preventDefault();
    const {lat, lng} = marker.getLatLng();
    selectPoint(lat + delta[0] * .0001, lng + delta[1] * .0001);
    if (connected && simulating) setLocationArrows();
}

function toggleLayers(open) {
    element('layer-list').hidden = !open;
    element('layers').setAttribute('aria-expanded', String(open));
}

function zoomAt(anchor, out = false) {
    const zoom = map.getZoom() + (out ? -1 : 1);
    const bounded = Math.max(map.getMinZoom(), Math.min(map.getMaxZoom(), zoom));
    map.setZoomAround(anchor, bounded);
}

function zoomAnchor() {
    if (marker && view === 'point') {
        const pin = map.latLngToContainerPoint(marker.getLatLng());
        const size = map.getSize();
        if (pin.x >= mapOffset() && pin.x < size.x && pin.y >= 0 && pin.y < size.y) return pin;
    }
    return viewportCenter();
}

function initializeMap() {
    map = L.map('map', {
        zoomControl: false, keyboard: false, doubleClickZoom: false,
        // Keep the fractional world fit. Animated zoom ignores further
        // wheel and button events until the previous transition ends.
        zoomAnimation: false, wheelPxPerZoomLevel: 30, wheelDebounceTime: 60,
        zoomSnap: 0, maxZoom: 19, trackResize: false, worldCopyJump: true
    });
    map.attributionControl.setPrefix(false);
    map.setMinZoom(worldZoom());
    showWorld();
    const styles = element('layer');
    styles.add(new Option('Auto', 'auto'));
    for (const name of Object.keys(layers)) styles.add(new Option(name, name));
    updateLayer();
    document.addEventListener('themechange', updateLayer);
    // Adding and subtracting a zoom step can leave a fractional remainder.
    const atWorldZoom = zoom => zoom <= map.getMinZoom() + 1e-8;
    const updateWorldControls = () => {
        const atMinimum = atWorldZoom(map.getZoom());
        element('zoom-out').disabled = atMinimum;
        element('map').classList.toggle('overview', atMinimum);
    };
    map.on('zoomend', updateWorldControls);
    updateWorldControls();
    map.on('movestart', () => { worldView = false; });
    map.on('dblclick', event => {
        if (drawing || playing) return;
        if (event.originalEvent.shiftKey) return zoomAt(event.containerPoint, true);
        showView('point');
        const point = mapPosition(event.latlng);
        selectPoint(point.lat, point.lng);
        zoomAt(event.containerPoint);
    });
    map.on('click', event => {
        toggleLayers(false);
        if (drawing) addWaypoint(mapPosition(event.latlng));
    });
    element('crosshair').addEventListener('click', event => {
        event.stopPropagation();
        const pos = mapPosition(map.containerPointToLatLng(viewportCenter()));
        showView('point');
        selectPoint(pos.lat, pos.lng);
    });
    element('recenter').addEventListener('click', () => {
        if (view === 'route' && track.length) fitRoute();
        else if (marker) centerPoint(marker.getLatLng());
        else showWorld();
    });
    element('zoom-in').addEventListener('click', () => zoomAt(zoomAnchor()));
    element('zoom-out').addEventListener('click', () => {
        const zoom = map.getZoom() - 1;
        if (atWorldZoom(zoom)) showWorld();
        else zoomAt(zoomAnchor(), true);
    });
    element('layers').addEventListener('click', () => toggleLayers(element('layer-list').hidden));
    styles.addEventListener('change', () => {
        updateLayer();
        toggleLayers(false);
    });
    let offset = mapOffset();
    new ResizeObserver(() => {
        const refit = worldView && !marker;
        map.invalidateSize();
        const next = mapOffset();
        if (refit) {
            // Avoid Leaflet's animated zoom when raising the minimum.
            map.setMinZoom(-1);
            showWorld();
        } else if (offset !== next) {
            map.panBy([(offset - next) / 2, 0], {animate: false});
        }
        map.setMinZoom(worldZoom());
        updateWorldControls();
        offset = next;
    }).observe(element('map'));
}

// ZIP terminology also applies in US postal territories and the
// freely associated states. Use postcode for other markets.
const zipCountries = new Set(['US', 'AS', 'GU', 'MP', 'PR', 'VI', 'FM', 'MH', 'PW', 'PH']);
function updateLocationPrompt(country, fuelOnly = false) {
    const label = zipCountries.has(country) ? 'ZIP code' : 'Postcode';
    const prompt = label + ', city, address, or coordinates';
    for (const id of fuelOnly ? ['fuel-city'] : ['place', 'coordinates']) {
        const field = element(id);
        field.placeholder = prompt;
        if (id === 'place') field.setAttribute('aria-label', prompt);
        else document.querySelector('label[for="' + id + '"]').textContent = prompt;
    }
}

function initializeWorkspace() {
    element('place').addEventListener('input', cancelSearch);
    element('search-form').addEventListener('submit', event => {
        event.preventDefault();
        searchPoint(element('place'));
    });
    document.addEventListener('keydown', handleKeyDown);
    element('copy').addEventListener('click', async () => {
        try {
            await navigator.clipboard.writeText(element('coordinates').value);
            mapNote('Coordinates copied.');
        } catch {
            element('coordinates').select();
            mapNote('Use your keyboard to copy the coordinates.');
        }
    });
    try { initializeMap(); } catch {
        map = null;
        element('map-tools').hidden = element('crosshair').hidden = true;
        mapNote('Map unavailable. You can still enter coordinates.', 8000);
    }
    initializeUnits();
    updateLocationPrompt(roadCountry);
    // Optional fuel features cannot prevent map and route startup.
    try { initializeFuel(); } catch (error) {
        console.error('Fuel controls unavailable', error);
        element('fuel-button').disabled = true;
    }
}
