// Display units only. Coordinates, route distances and playback use their
// original precision regardless of the active map or the user's preference.
'use strict';

const KM_PER_MILE = 1.609344;
const LITRES = {L: 1, 'US gal': 3.785411784, 'imp gal': 4.54609};
const unitChoices = {auto: 'Auto', metric: 'Metric', us: 'US', imperial: 'Imperial'};
let unitPreference = 'auto';
let roadCountry = '';
let roadSpeed = 'km/h';
let speedUnit, useMiles, mapScale;

function roadUnits(country, localSpeed, preference) {
    const auto = preference === 'auto';
    const mph = auto ? localSpeed === 'mph' : preference !== 'metric';
    // Puerto Rico posts speed limits in mph and distances in kilometres.
    return {speed: mph ? 'mph' : 'km/h', miles: mph && !(auto && country === 'PR')};
}

function routeDistance(meters) {
    if (meters < 100) {
        const value = useMiles ? meters / .3048 : meters;
        return Math.max(1, Math.round(value)) + (useMiles ? ' ft' : ' m');
    }
    return (meters / (useMiles ? 1609.344 : 1000)).toFixed(2) + (useMiles ? ' mi' : ' km');
}

// Automatic fuel prices follow each source's local sale unit. For example,
// the UK uses mph for roads but prices petrol per litre.
function fuelRate(price, unit, preference) {
    if (preference === 'auto') return {price, unit};
    if (Object.hasOwn(LITRES, unit)) {
        const target = preference === 'metric' ? 'L' : preference === 'us' ? 'US gal' : 'imp gal';
        return {price: price * LITRES[target] / LITRES[unit], unit: target};
    }
    if (preference !== 'metric') {
        if (unit === 'kg') return {price: price * .45359237, unit: 'lb'};
        if (unit === 'm³') return {price: price * .3048 ** 3, unit: 'ft³'};
    }
    return {price, unit};
}

// Only the header writes a preference. A field follows that setting until
// its own menu is changed, including while crossing a border in Auto.
function fieldPreference(picker) {
    return picker.value === 'default' ? unitPreference : picker.value;
}

function updateUnits() {
    const next = roadUnits(roadCountry, roadSpeed, unitPreference);
    const header = element('units').parentElement;
    header.querySelector('span').textContent = next.speed;
    const mode = unitChoices[unitPreference];
    const country = unitPreference === 'auto' && roadCountry;
    header.title = 'Default units · ' + mode + (country ? ' (' + country + ')' : '');

    const picker = element('speed-units');
    const label = 'Use default · ' + mode + ' (' + next.speed + ')';
    picker.options[0].textContent = label;
    element('speed-mode').textContent = picker.value === 'default' ? 'Default' : unitChoices[picker.value];
    picker.parentElement.title = 'Speed units · ' + picker.selectedOptions[0].textContent;
    const speed = roadUnits(roadCountry, roadSpeed, fieldPreference(picker)).speed;
    const speedChanged = speed !== speedUnit;
    if (speedChanged) {
        speedUnit = speed;
        updateSpeedUnits();
    }
    const distanceChanged = next.miles !== useMiles;
    if (distanceChanged) {
        useMiles = next.miles;
        mapScale?.remove();
        if (map) mapScale = L.control.scale({imperial: useMiles, metric: !useMiles}).addTo(map);
    }
    if (speedChanged || distanceChanged) updateTrackControls();
}

function useLocationUnits(lat, lng) {
    const coder = globalThis.countryCoder;
    if (!coder) return;
    const location = [lng, lat];
    const country = coder.iso1A2Code(location, {level: 'territory'});
    const speed = coder.roadSpeedUnit(location);
    // Open water has no road standard. Keep the last known land setting.
    if (!speed || (country === roadCountry && speed === roadSpeed)) return;
    roadCountry = country;
    updateLocationPrompt(country);
    roadSpeed = speed;
    updateUnits();
}

function initializeUnits() {
    try {
        const saved = localStorage.getItem('locaport-units');
        if (Object.hasOwn(unitChoices, saved)) unitPreference = saved;
    } catch { /* Private browsing can disable storage. */ }

    const defaults = element('units');
    defaults.value = unitPreference;
    defaults.addEventListener('change', () => {
        unitPreference = defaults.value;
        try { localStorage.setItem('locaport-units', unitPreference); } catch { /* Tab only */ }
        updateUnits();
    });
    element('speed-units').value = 'default';
    element('speed-units').addEventListener('change', updateUnits);

    roadCountry = element('fuelCountry').dataset.country;
    // Packaged apps and terminals may launch Python with a regionless locale.
    // Use an explicit browser region until the map provides a country.
    if (!roadCountry) {
        try {
            roadCountry = new Intl.Locale(navigator.language).region || '';
        } catch { /* Retain generic defaults on older browsers. */ }
    }
    roadSpeed = globalThis.countryCoder?.roadSpeedUnit(roadCountry) ||
        (['GB', 'US'].includes(roadCountry) ? 'mph' : 'km/h');
    if (map) {
        const followMap = () => {
            if (map.getZoom() < 3) return;
            const {lat, lng} = visibleCenter();
            if (validPoint(lat, lng)) useLocationUnits(lat, lng);
        };
        map.on('moveend', followMap);
        followMap();
    }
    updateUnits();
}
