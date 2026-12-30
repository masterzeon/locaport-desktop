// LocaPort device controls. Modified 2026-12-28 under GPLv3. See NOTICE.md.
'use strict';

const element = id => document.getElementById(id);
let connected = false;
let deviceSession = null;
let connecting = false;
let configuringWifi = false;
let refreshing = false;
let discoveryRetry;
let searching = false;
let busy = false;
let stopping = false;
let nextPoint = null;
let stopped = false;
let simulating = false;
let view = 'point';

function statusMessage(text, error = false) {
    const message = element('device-status');
    message.textContent = text;
    message.classList.toggle('text-danger', error);
    element('developer-help').hidden = true;
}

function parsePoint(text) {
    const parts = text.trim().split(/\s*,\s*|\s+/);
    if (parts.length !== 2 || !parts.every(part => /^[+-]?(?:\d+\.?\d*|\.\d+)$/.test(part))) return null;
    const [lat, lng] = parts.map(Number);
    return Math.abs(lat) <= 90 && Math.abs(lng) <= 180 ? {lat, lng} : null;
}

function isPostalCode(query) {
    return /^(?:\d{3,7}|\d{5}-\d{4}|\d{3}-\d{4}|[a-z]\d[a-z] ?\d[a-z]\d)$/i.test(query);
}

function updateControls() {
    const query = element('coordinates').value.trim();
    const point = parsePoint(query);
    const address = /\p{L}/u.test(query) || isPostalCode(query);
    element('connectText').textContent = connected ? 'Connected' : connecting ? 'Connecting…' : 'Connect Device';
    element('spinner').hidden = !connecting;
    element('refresh').classList.toggle('busy', refreshing);
    const badge = element('connection-state');
    badge.textContent = stopped ? 'Offline' : stopping ? 'Stopping' : connecting ? 'Connecting'
        : simulating ? 'Simulating' : connected ? 'Connected' : 'Disconnected';
    badge.classList.toggle('ready', connected);
    badge.classList.toggle('pending', connecting || stopping);
    const phone = element('device').value && JSON.parse(element('device').value);
    const locked = stopped || connected || connecting || stopping || configuringWifi || refreshing;
    element('connect').hidden = connected;
    element('connect').disabled = locked || !phone;
    element('device').disabled = element('refresh').disabled = locked;
    element('setup-wifi').hidden = connected || phone?.ConnectionType !== 'USB';
    element('setup-wifi').disabled = locked;
    element('disconnect').hidden = !connected;
    element('save-point').disabled = element('copy').disabled = !point;
    element('copy').hidden = address;
    element('find-address').hidden = !address;
    element('find-address').disabled = searching;
    element('set-location').disabled = !connected || !point || busy || stopping;
    element('stop-location').disabled = element('disconnect').disabled = !connected || stopping || busy;
    element('exit').disabled = stopped || connecting || configuringWifi || stopping || busy;
    element('location-help').textContent = address
        ? (searching ? 'Looking up place…' : 'Press Enter or click search to find this place.')
        : !point ? (query ? 'Use latitude, longitude. Example: 40.73, -73.99.'
            : 'Search by business or landmark name, or double-click the map.')
        : !connected ? 'Connect a device to simulate this location.'
        : simulating ? 'Simulation active. Use the arrow keys to move.' : 'Ready to simulate this location.';
    if (typeof updateTrackControls === 'function') updateTrackControls();
}

function requestSucceeded(response) {
    // A custom URL scheme carries the handler's status in a response header.
    const status = Number(response.headers.get('X-LocaPort-Status'));
    return response.ok && (!status || (status >= 200 && status < 300));
}

async function requestDevice(path, body) {
    const headers = {'Content-Type': 'application/json'};
    if (deviceSession && ['/set_location', '/stop_location', '/stop_tunnel', '/exit'].includes(path)) {
        headers['X-LocaPort-Session'] = deviceSession;
    }
    const response = await fetch(path, body === undefined ? {} : {
        method: 'POST', headers, body: JSON.stringify(body)
    });
    const data = response.headers.get('content-type')?.includes('application/json')
        ? await response.json() : await response.text();
    if (data?.developer_mode_required) {
        element('developer-usb').hidden = body?.connType !== 'USB';
        element('developerModeRequiredModal').showModal();
        throw new Error('Enable Developer Mode on your iPhone, then reconnect.');
    }
    if (data?.session_changed) {
        connected = simulating = false;
        deviceSession = nextPoint = null;
        if (typeof pauseRoute === 'function') pauseRoute(true);
    }
    if (!requestSucceeded(response) || data?.error || data?.Error) {
        throw new Error(data?.error || data?.Error || 'Device request failed. Check the connection.');
    }
    if (path === '/connect_device' && data?.connected) deviceSession = response.headers.get('X-LocaPort-Session');
    if (path === '/stop_tunnel' || path === '/exit') deviceSession = null;
    return data;
}

async function populateDeviceList(retries = 3) {
    clearTimeout(discoveryRetry);
    if (stopped || stopping || configuringWifi || refreshing || connected || connecting) return;
    refreshing = true;
    const dropdown = element('device');
    dropdown.replaceChildren(new Option('Looking for devices…', ''));
    updateControls();
    if (retries === 3) statusMessage('Looking for devices…');
    try {
        const data = await requestDevice('/list_devices');
        if (stopped || stopping) return;
        dropdown.replaceChildren();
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
        if (dropdown.value) statusMessage('');
        else {
            const retry = retries > 0 && !document.hidden;
            statusMessage('Unlock your iPhone and check USB or Wi-Fi. ' +
                (retry ? 'Looking again shortly…' : 'Click Refresh to try again.'));
            if (retry) discoveryRetry = setTimeout(() => {
                if (!document.hidden) populateDeviceList(retries - 1);
            }, 5000);
        }
    } catch (error) {
        statusMessage(error.message, true);
    } finally {
        if (!dropdown.value) dropdown.replaceChildren(new Option('No devices found', ''));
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
        if (result.warning) element('developer-help').hidden = false;
    } catch (error) {
        statusMessage(error.message, true);
    } finally {
        configuringWifi = false;
        updateControls();
    }
}

async function connectDevice() {
    if (stopped || configuringWifi || connecting || connected || !element('device').value) return;
    const phone = JSON.parse(element('device').value);
    connecting = true;
    updateControls();
    statusMessage('Opening the location service. Image setup may send a hardware ID to Apple for signing.');
    try {
        const data = await requestDevice('/connect_device', {
            udid: phone.Identifier, connType: phone.ConnectionType
        });
        if (data?.connected !== true) throw new Error('Location service unavailable. Refresh and reconnect.');
        connected = true;
        const via = data.transport === 'USB' ? 'USB' : 'Wi-Fi';
        statusMessage('Location service ready via ' + via + '.');
    } catch (error) {
        statusMessage(error.message, true);
        if (element('developerModeRequiredModal').open) element('developer-help').hidden = false;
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
            simulating = true;
            target = nextPoint;
        } while (connected && target);
        if (!quiet && connected && !stopping) statusMessage('Location sent to the device.');
    } catch (error) {
        const retry = connected ? ' Reconnect to retry.' : '';
        connected = false;
        simulating = false;
        if (typeof pauseRoute === 'function') pauseRoute();
        nextPoint = null;
        statusMessage('Simulation failed. ' + error.message + retry, true);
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
    if (typeof pauseRoute === 'function') pauseRoute(true);
    updateControls();
    try {
        await requestDevice(disconnect ? '/stop_tunnel' : '/stop_location', {});
        if (disconnect) connected = false;
        simulating = false;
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
    input.addEventListener('input', () => {
        delete input.dataset.match;
        clearPlaceMatch();
        cancelSearch();
        updateControls();
        if (!parsePoint(input.value)) clearMarker();
    });
    input.addEventListener('change', () => {
        // Blurring an address after Enter can fire change with the
        // resolved coordinates. Keep its address for the fuel dialog.
        if (input.value !== input.dataset.match && parsePoint(input.value)) searchPoint(input);
    });
    input.addEventListener('keydown', event => {
        if (event.key === 'Enter' && !event.isComposing) {
            event.preventDefault();
            searchPoint(input);
        }
    });
    element('find-address').addEventListener('click', () => searchPoint(input));
    element('refresh').addEventListener('click', () => populateDeviceList());
    element('setup-wifi').addEventListener('click', setupWifi);
    element('connect').addEventListener('click', connectDevice);
    element('disconnect').addEventListener('click', disconnectDevice);
    element('set-location').addEventListener('click', () => setLocation());
    element('stop-location').addEventListener('click', () => stopLocation());
    element('enable-developer').addEventListener('click', () => {
        element('developerModeRequiredModal').close();
        continueAfterDeveloperModeRequired();
    });
    element('exit').addEventListener('click', () => element('exit-dialog').showModal());
    element('confirm-exit').addEventListener('click', exitApp);
    element('about-button').addEventListener('click', () => element('about').showModal());
    for (const button of document.querySelectorAll('.close')) {
        button.addEventListener('click', () => button.closest('dialog').close());
    }
    initializeWorkspace();
    initializeTracks();
    populateDeviceList();
});

async function continueAfterDeveloperModeRequired() {
    const phone = JSON.parse(element('device').value);
    connecting = true;
    updateControls();
    statusMessage('Waiting for the phone to restart…');
    try {
        await requestDevice('/enable_developer_mode', {udid: phone.Identifier});
        statusMessage('Check for a confirmation on the iPhone. Unlock it, refresh and reconnect.');
    } catch (error) {
        statusMessage(error.message, true);
        element('developer-help').hidden = false;
    } finally {
        connecting = false;
        updateControls();
    }
}

async function exitApp() {
    element('exit-dialog').close();
    pauseRoute(true);
    stopping = true;
    updateControls();
    try {
        await requestDevice('/exit', {});
        connected = simulating = false;
        stopped = true;
        statusMessage('LocaPort has stopped.');
    } catch (error) {
        statusMessage(error.message, true);
    } finally {
        stopping = false;
        updateControls();
    }
}
