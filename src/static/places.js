// User-submitted OpenStreetMap searches shared by Point, the map and fuel.
'use strict';

let searchRequest;
let lastLookup = -Infinity;
let recentLookup;
let forgetLookup;

function cancelSearch() {
    if (!searchRequest) return;
    searchRequest.abort();
    searchRequest = null;
    if (element('place-dialog').open) element('place-dialog').close();
    searching = false;
    element('search-form').classList.remove('busy');
    element('search').disabled = false;
    updateControls();
}

// Provider labels are untrusted text, including the names of businesses.
function renderPlace(container, place, showCoordinates = false) {
    container.replaceChildren();
    container.hidden = !place;
    if (!place) return;
    const {name, display_name: label, lat, lng} = place;
    const heading = document.createElement('strong');
    heading.textContent = name || label || 'Map location';
    container.append(heading);
    if (label && name && label !== name) {
        const address = document.createElement('span');
        address.textContent = label.startsWith(name + ', ') ? label.slice(name.length + 2) : label;
        container.append(address);
    }
    if (showCoordinates) {
        const coords = document.createElement('small');
        coords.textContent = lat.toFixed(6) + ', ' + lng.toFixed(6);
        container.append(coords);
    }
}

function choosePlace(query, matches) {
    const dialog = element('place-dialog');
    const list = element('place-choices');
    element('place-query').textContent = 'Matches for “' + query + '”';
    let choice = null;
    for (const place of matches) {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'place-match';
        renderPlace(button, place, true);
        button.addEventListener('click', () => {
            choice = place;
            dialog.close();
        });
        list.append(button);
    }
    return new Promise(resolve => {
        dialog.addEventListener('close', () => {
            list.replaceChildren();
            element('place-query').textContent = '';
            resolve(choice);
        }, {once: true});
        dialog.showModal();
        list.firstElementChild.focus();
    });
}

function placeMatches(rows) {
    const matches = new Map();
    const numeric = value => typeof value === 'number' ||
        (typeof value === 'string' && /^[+-]?\d+(\.\d+)?$/.test(value));
    const text = value => typeof value === 'string' ? value.trim().slice(0, 500) : '';
    if (!Array.isArray(rows)) return [];
    for (const row of rows.slice(0, 8)) {
        if (!numeric(row?.lat) || !numeric(row.lon)) continue;
        const lat = +row.lat, lng = +row.lon;
        if (!validPoint(lat, lng)) continue;
        const name = text(row.name);
        const label = text(row.display_name);
        const key = [lat, lng, name || label].join('|');
        if (matches.has(key)) continue;
        const address = row.address && typeof row.address === 'object' ?
            Object.fromEntries(Object.entries(row.address).filter(([, value]) => typeof value === 'string')) : null;
        const boundingbox = Array.isArray(row.boundingbox) ? row.boundingbox : null;
        matches.set(key, {lat, lng, name, display_name: label, address, boundingbox});
    }
    return [...matches.values()];
}

// Only submit complete queries on Enter or an explicit click. Neither
// ordinary typing nor leaving an address field sends it to the geocoder.
async function lookup(query, country = '', reverse = null) {
    cancelSearch();
    const host = document.documentElement.dataset.geocoder;
    if (!host) return mapNote('Online place search is disabled. Check the geocoder host setting.');
    const zip = !reverse && isPostalCode(query);
    const interactive = !reverse && !zip && !country;
    const controller = new AbortController();
    searchRequest = controller;
    let timeout;
    searching = true;
    element('search').disabled = true;
    element('search-form').classList.add('busy');
    updateControls();
    try {
        const url = new URL(reverse ? '/reverse' : '/search', 'https://' + host);
        url.search = new URLSearchParams({format: 'jsonv2', addressdetails: 1});
        if (reverse) {
            url.searchParams.set('lat', reverse.lat.toFixed(3));
            url.searchParams.set('lon', reverse.lng.toFixed(3));
            url.searchParams.set('zoom', 16);
        } else {
            const plusFour = /^\d{5}-\d{4}$/.test(query);
            url.searchParams.set(zip ? 'postalcode' : 'q', plusFour ? query.slice(0, 5) : query);
            // Free-form search includes POIs as well as streets and cities.
            url.searchParams.set('limit', interactive ? 8 : zip ? 5 : 1);
            if (plusFour) country = 'US';
            if (country) url.searchParams.set('countrycodes', country.toLowerCase());
        }
        let matches = recentLookup?.url === url.href && recentLookup.matches;
        if (!matches) {
            // One shared throttle for map, point, stations and reverse lookups.
            const wait = lastLookup + 1050 - performance.now();
            if (wait > 0) await new Promise(resolve => setTimeout(resolve, wait));
            if (searchRequest !== controller) return;
            lastLookup = performance.now();
            timeout = setTimeout(() => controller.abort(), 10000);
            const response = await fetch(url, {
                signal: controller.signal, credentials: 'omit', redirect: 'error', cache: 'no-store'
            });
            if (!response.ok) throw new Error();
            const data = await response.json();
            clearTimeout(timeout);
            if (searchRequest !== controller) return;
            matches = placeMatches(reverse ? [data] : data);
            // Retain only the last lookup, in memory, to allow re-selection.
            recentLookup = {url: url.href, matches};
            clearTimeout(forgetLookup);
            forgetLookup = setTimeout(() => { recentLookup = null; }, 60000);
        }
        if (!matches.length) {
            mapNote('No matching place found. Try including the city and country.');
            return;
        }
        if (interactive && matches.length > 1) return await choosePlace(query, matches);
        // Postal codes overlap across countries. Prefer the local match.
        const local = zip && matches.find(item => item.address?.country_code?.toUpperCase() === roadCountry);
        return local || matches[0];
    } catch {
        if (searchRequest === controller) mapNote('Search unavailable. Enter coordinates or double-click the map.');
    } finally {
        clearTimeout(timeout);
        if (searchRequest === controller) cancelSearch();
    }
}
