// Local route and bookmark data stays in this window until explicitly exported.
'use strict';

const POINT_LIMIT = 25000;
const SAVE_LIMIT = 500;
let saved = [], savedLayer, editing = -1;
let track = [], line, routeStart, routeEnd;
let drawing = false, playing = false, paused = false, pendingLeg = null;
let legStarts = [], distances = [], elapsedMeters = 0, timer;
const totalMeters = () => distances.at(-1) || 0;

function validPoint(lat, lng) {
    return Number.isFinite(lat) && Number.isFinite(lng) && Math.abs(lat) <= 90 && Math.abs(lng) <= 180;
}

function showView(next) {
    cancelPosition();
    if (view === 'route' && next !== view) {
        pauseRoute();
        drawMode(false);
    }
    view = next;
    for (const tab of document.querySelectorAll('[data-view]')) {
        const selected = tab.dataset.view === view;
        element(tab.dataset.view + '-view').hidden = !selected;
        tab.setAttribute('aria-pressed', String(selected));
    }
    element('files').hidden = view === 'point';
    element('set-location').hidden = view !== 'point';
    element('play').hidden = view !== 'route';
    if (view === 'route' && track.length) fitRoute();
    updateControls();
}

function editPoint(index = -1) {
    const point = index < 0 ? parsePoint(element('coordinates').value) : saved[index];
    if (!point) return;
    if (index < 0 && saved.length >= SAVE_LIMIT) return mapNote('Saved location limit reached.');
    editing = index;
    element('point-name').value = point.name || (index < 0 && selectedAddress?.name?.slice(0, 100)) || '';
    element('point-note').value = point.description || '';
    element('delete-point').hidden = index < 0;
    element('save-dialog').showModal();
    element('point-name').focus();
}

function renderSaved() {
    const list = element('saved-list');
    list.replaceChildren();
    savedLayer?.clearLayers();
    for (const [index, point] of saved.entries()) {
        const pick = () => {
            showView('point');
            selectPoint(point.lat, point.lng, true);
        };
        const row = document.createElement('li');
        const name = document.createElement('button');
        name.textContent = point.name;
        name.title = point.description;
        name.addEventListener('click', pick);
        const edit = document.createElement('button');
        edit.textContent = 'Edit';
        edit.className = 'link';
        edit.addEventListener('click', () => editPoint(index));
        row.append(name, edit);
        list.append(row);
        if (!savedLayer) continue;
        const label = document.createElement('span');
        label.textContent = point.name;
        const icon = L.divIcon({className: 'saved-pin', iconSize: [18, 18]});
        L.marker([point.lat, point.lng], {icon, title: point.name}).bindTooltip(label)
            .on('click', pick).on('contextmenu', () => editPoint(index)).addTo(savedLayer);
    }
    element('saved-help').textContent = saved.length ? 'Saved in this window. Export to keep a copy.'
        : 'Save a point from the map or import a GPX, KML or GeoJSON file.';
    updateTrackControls();
}

// Only extract supported route data. Imported markup never becomes a DOM tree.
function parseTrackXml(text, add) {
    if (/<!DOCTYPE|<!ENTITY/i.test(text)) throw new Error('Unsupported XML declarations.');
    const invalid = () => { throw new Error('Check the GPX or KML file.'); };
    const parser = new saxes.SaxesParser({xmlns: true});
    const stack = [];
    const containers = ['Document', 'Folder', 'Placemark', 'Point', 'LineString', 'MultiGeometry'];
    const children = new Map([
        ['gpx', ['wpt', 'trk', 'rte']], ['trk', ['trkseg']], ['trkseg', ['trkpt']],
        ['rte', ['rtept']], ['wpt', ['name', 'desc', 'description']],
        ['kml', containers], ['Document', containers], ['Folder', containers],
        ['Placemark', ['name', 'desc', 'description', 'Point', 'LineString', 'MultiGeometry']],
        ['MultiGeometry', ['Point', 'LineString', 'MultiGeometry']],
        ['Point', ['coordinates']], ['LineString', ['coordinates']]
    ]);
    parser.on('error', invalid);
    parser.on('doctype', invalid);
    parser.on('opentag', ({local, uri, attributes}) => {
        if (stack.length >= 64) invalid();
        const parent = stack.at(-1);
        if (!parent && local !== 'gpx' && local !== 'kml') invalid();
        if (parent?.tag === 'coordinates') invalid();
        if (parent && (uri !== stack[0].uri || !children.get(parent.tag)?.includes(local))) {
            stack.push({}); // Ignore extensions and their entire subtree.
            return;
        }
        const node = {tag: local, uri, label: parent?.label};
        stack.push(node);
        if (local === 'Placemark' || local === 'wpt') node.label = {};
        if (local === 'wpt' || local === 'rtept' || local === 'trkpt') {
            const lat = attributes.lat?.value.trim(), lng = attributes.lon?.value.trim();
            if (!lat || !lng) throw new Error('Missing coordinates.');
            add(+lat, +lng, node.label);
        }
        if (['name', 'desc', 'description', 'coordinates'].includes(local)) node.text = '';
    });
    const readText = value => {
        const node = stack.at(-1);
        if (node?.text !== undefined) node.text += value;
    };
    parser.on('text', readText);
    parser.on('cdata', readText);
    parser.on('closetag', () => {
        const {tag, label, text} = stack.pop();
        if (tag === 'name') label.name = text;
        if (tag === 'desc' || tag === 'description') label.description = text;
        if (tag !== 'coordinates') return;
        const point = stack.at(-1).tag === 'Point';
        if (!text.trim()) throw new Error('Missing coordinates.');
        for (const [pair] of text.matchAll(/\S+/g)) {
            const [lng, lat] = pair.split(',', 2);
            if (!lat || !lng) throw new Error('Missing coordinates.');
            add(+lat, +lng, point ? label || {} : null);
        }
    });
    parser.write(text).close();
}

function parseFile(text) {
    const points = [], path = [];
    function add(lat, lng, details) {
        if (!validPoint(lat, lng)) throw new Error('The file contains invalid coordinates.');
        if (details) {
            if (points.length >= SAVE_LIMIT) throw new Error('Import up to 500 saved locations.');
            // GPX and KML labels can follow their coordinates.
            points.push({lat, lng, details});
        } else {
            if (path.length >= POINT_LIMIT) throw new Error('Import up to 25,000 route points.');
            path.push([lat, lng]);
        }
    }
    if (text.trimStart().startsWith('<')) {
        parseTrackXml(text, add);
    } else {
        const json = JSON.parse(text);
        const features = json.type === 'FeatureCollection' ? json.features : [json];
        for (const item of features) {
            const {type, coordinates} = item.geometry || item;
            if (type === 'Point') add(coordinates[1], coordinates[0], item.properties || {});
            if (type === 'LineString' || type === 'MultiLineString') {
                for (const segment of type === 'LineString' ? [coordinates] : coordinates) {
                    for (const [lng, lat] of segment) add(lat, lng);
                }
            }
        }
    }
    if (!points.length && !path.length) throw new Error('No points or tracks found.');
    const locations = points.map(({lat, lng, details}) => ({
        lat, lng, name: String(details.name || 'Saved point').slice(0, 100),
        description: String(details.description || '').slice(0, 500)
    }));
    return {points: locations, path};
}

async function importFile(event) {
    const [file] = event.target.files;
    event.target.value = '';
    if (!file) return;
    try {
        if (file.size > 4 * 1024 * 1024) throw new Error('Choose a file under 4 MB.');
        const {points, path} = parseFile(await file.text());
        if (points.length + saved.length > SAVE_LIMIT) throw new Error('Too many saved locations.');
        pauseRoute(true);
        drawMode(false);
        saved.push(...points);
        renderSaved();
        if (path.length) {
            track = path;
            legStarts = [0];
            renderTrack();
            showView('route');
        } else {
            showView('saved');
            selectPoint(points[0].lat, points[0].lng, true);
        }
    } catch (error) {
        mapNote(error.constructor === Error ? error.message : 'Invalid GPX, KML or GeoJSON file.');
    }
}

function exportFile() {
    const features = saved.map(({lat, lng, name, description}) => ({
        type: 'Feature', properties: {name, description}, geometry: {type: 'Point', coordinates: [lng, lat]}
    }));
    if (track.length > 1) features.push({type: 'Feature', properties: {},
        geometry: {type: 'LineString', coordinates: track.map(([lat, lng]) => [lng, lat])}});
    const file = new Blob([JSON.stringify({type: 'FeatureCollection', features})], {type: 'application/geo+json'});
    const link = document.createElement('a');
    link.download = 'LocaPort.geojson';
    link.href = URL.createObjectURL(file);
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

function drawMode(on) {
    pendingLeg?.abort();
    pendingLeg = null;
    drawing = on;
    element('draw').setAttribute('aria-pressed', String(on));
    element('draw').lastChild.textContent = on ? ' Finish' : ' Draw track';
    element('map').classList.toggle('drawing', on);
    element('crosshair').hidden = !map || drawing || !!marker;
    updateTrackControls();
}

async function addWaypoint({lat, lng}) {
    if (!drawing || pendingLeg || !validPoint(lat, lng)) return;
    let segment = [[lat, lng]];
    if (track.length && element('snap').checked) {
        const [y, x] = track.at(-1);
        const controller = new AbortController();
        pendingLeg = controller;
        updateTrackControls();
        const timer = setTimeout(() => controller.abort(), 12000);
        try {
            const url = 'https://routing.openstreetmap.de/routed-foot/route/v1/walking/' +
                [x, y].join(',') + ';' + [lng, lat].join(',') + '?overview=full&geometries=geojson';
            const response = await fetch(url, {
                signal: controller.signal, credentials: 'omit', redirect: 'error', cache: 'no-store'
            });
            if (!response.ok) throw new Error();
            const data = await response.json();
            if (pendingLeg !== controller) return;
            const path = data.routes[0].geometry.coordinates;
            if (!path.length || path.length > POINT_LIMIT || !path.every(([x,y]) => validPoint(y,x))) throw new Error();
            segment = path.map(([x, y]) => [y, x]);
        } catch {
            if (pendingLeg === controller) mapNote('No walking path found. Turn off walking paths to draw a straight line.');
            return;
        } finally {
            clearTimeout(timer);
            if (pendingLeg === controller) pendingLeg = null;
            updateTrackControls();
        }
    }
    if (track.length + segment.length > POINT_LIMIT) return mapNote('Route limit reached.');
    legStarts.push(track.length);
    track.push(...segment);
    useLocationUnits(lat, lng);
    renderTrack();
}

function renderTrack() {
    pauseRoute(true);
    distances = [];
    line?.remove();
    routeStart?.remove();
    routeEnd?.remove();
    if (map && track.length) {
        distances = [0];
        for (let i = 1; i < track.length; i++) distances.push(totalMeters() + map.distance(track[i - 1], track[i]));
        line = L.polyline(track, {color: '#235dee', weight: 5, interactive: false}).addTo(map);
        const dot = {radius: 6, color: '#fff', fillOpacity: 1, weight: 3, interactive: false};
        routeStart = L.circleMarker(track[0], {...dot, fillColor: '#06936d'}).addTo(map);
        if (track.length > 1) routeEnd = L.circleMarker(track.at(-1), {...dot, fillColor: '#235dee'}).addTo(map);
    }
    updateTrackControls();
}

// Store the unrounded physical speed so a unit change during a trip
// never changes the simulation, even after multiple border crossings.
let customKmh = 8;

function updateSpeedUnits() {
    const factor = speedUnit === 'mph' ? KM_PER_MILE : 1;
    for (const option of element('speed').options) {
        if (!option.dataset.activity) continue;
        const value = Number((Number(option.value) / factor).toFixed(1));
        option.textContent = option.dataset.activity + ' · ' + value + ' ' + speedUnit;
    }
    const custom = element('custom-speed');
    custom.max = String(Math.floor(999.99 / factor * 100) / 100);
    custom.value = Number.isFinite(customKmh) ? String(Number((customKmh / factor).toFixed(2))) : '';
    custom.setAttribute('aria-label', 'Custom speed in ' + speedUnit);
    element('speed-unit').textContent = speedUnit;
}

function speedKmh() {
    const speed = element('speed').value;
    return speed === 'custom' ? customKmh : Number(speed);
}

function updateTrackControls() {
    const speed = speedKmh(), length = totalMeters();
    const validSpeed = speed >= .01 && speed <= 999.99;
    element('draw').disabled = !map || playing;
    element('undo').disabled = element('clear-track').disabled = !track.length || playing || !!pendingLeg;
    element('import').disabled = playing || !!pendingLeg;
    element('export').disabled = !saved.length && track.length < 2;
    element('play').disabled = !connected || stopping || (!playing && (!length || busy || !validSpeed || !!pendingLeg));
    element('play-label').textContent = playing ? 'Pause' : paused ? 'Resume route' : 'Play route';
    element('custom-speed-field').hidden = element('speed').value !== 'custom';
    element('route-status').textContent = pendingLeg ? 'Finding a walking path…'
        : !validSpeed ? 'Enter a speed from 0.01 to ' + element('custom-speed').max + ' ' + speedUnit + '.'
        : drawing ? 'Click the map to add points, then select Finish.'
        : !length ? 'Draw two or more points, or import a GPX track.'
        : routeDistance(length) + ' · ' + Math.ceil((length - elapsedMeters) * .06 / speed)
            + ' min remaining' + (connected ? '' : ' · Connect to play');
}

function pauseRoute(reset = false) {
    clearTimeout(timer);
    // A pause can arrive before the first timer tick advances the distance.
    if (playing || reset) paused = !reset;
    playing = false;
    if (reset) elapsedMeters = 0;
    updateTrackControls();
}

// Interpolate by distance so sparse GPX tracks play at the selected speed.
function routePoint(path, meters, at) {
    let lo = 0, hi = meters.length - 1;
    if (at >= meters[hi]) return path[hi];
    while (hi - lo > 1) {
        const mid = (lo + hi) >> 1;
        if (meters[mid] <= at) lo = mid;
        else hi = mid;
    }
    const ratio = (at - meters[lo]) / (meters[hi] - meters[lo]);
    const [lat, lng] = path[lo], [endLat, endLng] = path[hi];
    const delta = ((endLng - lng + 540) % 360) - 180;
    return [lat + (endLat - lat) * ratio, (lng + delta * ratio + 540) % 360 - 180];
}

function togglePlayback() {
    if (playing) return pauseRoute();
    if (element('play').disabled) return;
    drawMode(false);
    paused = false;
    playing = true;
    let last = performance.now();
    const tick = async () => {
        if (!playing || !connected || stopping || !(speedKmh() >= .01 && speedKmh() <= 999.99)) return pauseRoute();
        const now = performance.now();
        elapsedMeters = Math.min(totalMeters(), elapsedMeters + (now - last) * speedKmh() / 3600);
        last = now;
        selectPoint(...routePoint(track, distances, elapsedMeters));
        await setLocation(true);
        if (!playing) return;
        if (elapsedMeters >= totalMeters()) {
            pauseRoute(true);
            return mapNote('Route complete. Stop to restore the real location.');
        }
        timer = setTimeout(tick, 750);
    };
    tick();
}

function initializeTracks() {
    if (map) savedLayer = L.layerGroup().addTo(map);
    for (const tab of document.querySelectorAll('[data-view]')) {
        tab.addEventListener('click', () => showView(tab.dataset.view));
    }
    element('draw').addEventListener('click', () => drawMode(!drawing));
    element('undo').addEventListener('click', () => {
        track.length = legStarts.pop() ?? 0;
        renderTrack();
    });
    element('clear-track').addEventListener('click', () => {
        drawMode(false);
        track = [];
        legStarts = [];
        renderTrack();
    });
    element('speed').addEventListener('change', updateTrackControls);
    element('custom-speed').addEventListener('input', event => {
        const input = event.target;
        customKmh = input.validity.valid ? input.valueAsNumber * (speedUnit === 'mph' ? KM_PER_MILE : 1) : NaN;
        updateTrackControls();
    });
    element('play').addEventListener('click', togglePlayback);
    element('import').addEventListener('click', () => element('track-file').click());
    element('track-file').addEventListener('change', importFile);
    element('export').addEventListener('click', exportFile);
    element('save-point').addEventListener('click', () => editPoint());
    element('delete-point').addEventListener('click', () => {
        saved.splice(editing, 1);
        element('save-dialog').close();
        renderSaved();
    });
    element('save-form').addEventListener('submit', event => {
        event.preventDefault();
        const name = element('point-name').value.trim();
        if (!name) return;
        const point = editing < 0 ? parsePoint(element('coordinates').value) : saved[editing];
        if (!point) return;
        saved[editing < 0 ? saved.length : editing] = {...point, name, description: element('point-note').value};
        element('save-dialog').close();
        renderSaved();
        mapNote('Location saved for this session.');
    });
    renderSaved();
}
