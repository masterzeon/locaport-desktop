// Loca-Port device controls. Modified 2026-12-27 under GPLv3. See NOTICE.md.
'use strict';

const element = id => document.getElementById(id);
let connected = false;
let connecting = false;
let configuringWifi = false;
let refreshing = false;
let busy = false;
let stopping = false;
let isPlaybackStopped = true;
let nextPoint = null;

function statusMessage(text, error = false) {
    const message = element('device-status');
    message.textContent = text;
    message.classList.toggle('text-danger', error);
}

function parsePoint(text) {
    const parts = text.trim().split(/\s*,\s*|\s+/);
    if (parts.length !== 2 || !parts.every(part => /^[+-]?(?:\d+\.?\d*|\.\d+)$/.test(part))) return null;
    const [lat, lng] = parts.map(Number);
    return Math.abs(lat) <= 90 && Math.abs(lng) <= 180 ? {lat, lng} : null;
}

function updateControls() {
    const point = parsePoint(element('coordinates').value);
    element('connectText').textContent = connected ? 'Connected' : connecting ? 'Connecting…' : 'Connect Device';
    element('spinner').style.display = connecting ? 'inline-block' : 'none';
    const phone = element('device').value && JSON.parse(element('device').value);
    const locked = connected || connecting || stopping || configuringWifi || refreshing;
    element('connect').disabled = locked || !phone;
    element('device').disabled = element('refresh').disabled = locked;
    element('setup-wifi').hidden = connected || phone?.ConnectionType !== 'USB';
    element('setup-wifi').disabled = locked;
    element('disconnect').style.display = connected ? 'inline-block' : 'none';
    element('set-location').disabled = !connected || !point || busy || stopping;
    element('stop-location').disabled = element('disconnect').disabled = !connected || stopping;
    element('location-help').textContent = !connected ? 'Connect a device to simulate a location.'
        : point ? 'Ready to simulate the selected coordinates.'
        : 'Double-click the map, search for a place, or enter latitude, longitude.';
}

async function requestDevice(path, body) {
    const response = await fetch(path, body === undefined ? {} : {
        method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)
    });
    const data = response.headers.get('content-type')?.includes('application/json')
        ? await response.json() : await response.text();
    if (data?.developer_mode_required) {
        if (body?.connType !== 'USB') throw new Error('Enable Developer Mode on the phone, then reconnect over Wi-Fi.');
        bootstrap.Modal.getOrCreateInstance(element('developerModeRequiredModal')).show();
        throw new Error('Enable Developer Mode on your phone, then reconnect.');
    }
    if (!response.ok || data?.error || data?.Error) {
        throw new Error(data?.error || data?.Error || 'Device request failed. Check the server log.');
    }
    return data;
}

async function populateDeviceList() {
    if (configuringWifi || refreshing || connected || connecting) return;
    refreshing = true;
    const dropdown = element('device');
    dropdown.replaceChildren();
    updateControls();
    statusMessage('Looking for devices…');
    try {
        const data = await requestDevice('/list_devices');
        let firstUSB;
        for (const connections of Object.values(data)) {
            for (const [label, devices] of Object.entries(connections)) {
                for (const device of devices) {
                    const version = device.ProductVersion ? ' · iOS ' + device.ProductVersion : '';
                    const option = new Option(label + ' · ' + device.DeviceName + version,
                                              JSON.stringify(device));
                    dropdown.add(option);
                    if (device.ConnectionType === 'USB' && !firstUSB) firstUSB = option;
                }
            }
        }
        if (firstUSB) firstUSB.selected = true;
        statusMessage(dropdown.value ? 'Select a device and connect. To set up Wi-Fi, select USB first.'
                                     : 'No devices found. Unlock your phone, connect by USB and refresh.');
    } catch (error) {
        statusMessage(error.message, true);
    } finally {
        refreshing = false;
        updateControls();
    }
}

async function setupWifi() {
    if (configuringWifi || connected || connecting || stopping || !element('device').value) return;
    const phone = JSON.parse(element('device').value);
    if (phone.ConnectionType !== 'USB') return;
    if (!window.confirm('Enable Wi-Fi connections on ' + phone.DeviceName +
        ' and pair this computer for wireless developer access? Only do this on a trusted computer.')) return;
    configuringWifi = true;
    updateControls();
    statusMessage('Setting up Wi-Fi. Keep the phone unlocked and connected by USB.');
    try {
        const result = await requestDevice('/setup_wifi', {udid: phone.Identifier, connType: 'USB'});
        if (!result?.wifi) throw new Error('Could not verify Wi-Fi setup.');
        statusMessage(result.warning || 'Wi-Fi enabled. Unplug USB, click Refresh and select Wi-Fi.');
    } catch (error) {
        statusMessage(error.message, true);
    } finally {
        configuringWifi = false;
        updateControls();
    }
}

async function connectDevice() {
    if (configuringWifi || connecting || connected || !element('device').value) return;
    const phone = JSON.parse(element('device').value);
    connecting = true;
    updateControls();
    statusMessage('Opening the location service. First use may require a developer image download.');
    try {
        const data = await requestDevice('/connect_device', {
            udid: phone.Identifier, connType: phone.ConnectionType
        });
        if (data?.connected !== true) throw new Error('Location service unavailable. Refresh and reconnect.');
        connected = true;
        const via = data.transport === 'USB' ? 'USB' : 'Wi-Fi';
        statusMessage('Location service ready on ' + phone.DeviceName + ' · iOS ' + data.ios_version + ' · ' + via);
    } catch (error) {
        statusMessage(error.message, true);
    } finally {
        connecting = false;
        updateControls();
    }
}

function setCoordinates(lat, lng) {
    element('coordinates').value = lat + ', ' + lng;
    updateControls();
}

async function setLocation(quiet = false) {
    if (!connected || stopping) return;
    const point = parsePoint(element('coordinates').value);
    if (!point) return;
    // During route playback keep only the latest pending point.
    if (busy) {
        nextPoint = point;
        return;
    }
    busy = true;
    updateControls();
    try {
        let target = point;
        do {
            nextPoint = null;
            await requestDevice('/set_location', target);
            target = nextPoint;
        } while (connected && target);
        if (!quiet && connected && !stopping) statusMessage('Location sent to the device.');
    } catch (error) {
        connected = false;
        nextPoint = null;
        statusMessage('Simulation failed. ' + error.message + ' Reconnect to retry.', true);
    } finally {
        busy = false;
        updateControls();
    }
}

function setLocationArrows() {
    return setLocation(true);
}

async function stopLocation(disconnect = false) {
    if (stopping || !connected) return;
    stopping = true;
    nextPoint = null;
    isPlaybackStopped = true;
    if (disconnect) connected = false;
    updateControls();
    try {
        await requestDevice(disconnect ? '/stop_tunnel' : '/stop_location', {});
        statusMessage(disconnect ? 'Disconnected.' : 'Simulation stopped.');
    } catch (error) {
        statusMessage('Could not confirm that simulation stopped. ' + error.message, true);
    } finally {
        stopping = false;
        updateControls();
    }
}

function disconnectDevice() {
    return stopLocation(true);
}

document.addEventListener('DOMContentLoaded', () => {
    const input = element('coordinates');
    element('device').addEventListener('change', updateControls);
    input.addEventListener('input', updateControls);
    input.addEventListener('keydown', event => {
        if (event.key === 'Enter') {
            event.preventDefault();
            handleSearch();
        }
    });
    populateDeviceList();
    document.addEventListener('keydown', handleKeyDown);
    initializeMap().catch(() => statusMessage('Map unavailable. You can still enter coordinates.', true));
});

async function continueAfterDeveloperModeRequired() {
    const phone = JSON.parse(element('device').value);
    connecting = true;
    updateControls();
    statusMessage('Waiting for the phone to restart…');
    try {
        await requestDevice('/enable_developer_mode', {udid: phone.Identifier});
        statusMessage('Unlock the phone, then connect again.');
    } catch (error) {
        statusMessage(error.message, true);
    } finally {
        connecting = false;
        updateControls();
    }
}

async function exitApp() {
    try {
        await requestDevice('/exit', {});
        connected = false;
        updateControls();
        statusMessage('Loca-Port has stopped. You can close this tab.');
    } catch (error) {
        statusMessage(error.message, true);
    }
}

async function handleSearch() {
    const input = element('coordinates').value.trim();
    if (!input) return;
    let point = parsePoint(input);
    try {
        if (!point) {
            const [result] = await new GeoSearch.OpenStreetMapProvider().search({query: input});
            if (input !== element('coordinates').value.trim()) return;
            if (!result) throw new Error('No matching place found.');
            point = {lat: result.y, lng: result.x};
        }
        const position = [point.lat, point.lng];
        if (!marker) marker = createMarker(position);
        else marker.setLatLng(position);
        map.setView(position, 13);
        setCoordinates(point.lat, point.lng);
    } catch (error) {
        statusMessage('Search failed. Enter latitude and longitude or double-click the map.', true);
    }
}
