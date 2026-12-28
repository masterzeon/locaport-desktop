// Run with node --test tests/controls.test.cjs. No browser or device required.
const assert = require('node:assert/strict');
const test = require('node:test');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');

function controls(fetch) {
    const elements = {};
    const document = {
        addEventListener() {},
        getElementById(id) {
            return elements[id] ??= {value: '', style: {}, classList: {toggle() {}}};
        }
    };
    const app = vm.createContext({document, fetch, get: document.getElementById});
    vm.runInContext(fs.readFileSync(path.join(__dirname, '../src/static/locaport.js'), 'utf8'), app);
    app.get('device').value = JSON.stringify({Identifier: 'test', ConnectionType: 'USB'});
    return app;
}

test('a missing tunnel never enables the buttons, even after choosing a point', async () => {
    const app = controls(() => Response.json({rsd_data: null}));
    await app.connectDevice();
    app.setCoordinates(1, 2);
    assert.equal(app.get('connectText').textContent, 'Connect Device');
    assert.match(app.get('device-status').textContent, /unavailable/);
    assert.equal(app.get('set-location').disabled, true);
    assert.equal(app.get('stop-location').disabled, true);
});

test('a ready device enables Stop, and only valid coordinates enable Simulate', async () => {
    const calls = [];
    const app = controls((url, request) => {
        calls.push([url, JSON.parse(request.body)]);
        return Response.json({connected: true, ios_version: '27.3.1'});
    });
    await app.connectDevice();
    assert.equal(app.get('stop-location').disabled, false);
    for (const invalid of ['', 'London', '91, 0', '0, -190', '0,']) {
        app.get('coordinates').value = invalid;
        app.updateControls();
        assert.equal(app.get('set-location').disabled, true);
    }
    app.setCoordinates(0, -74.51);
    assert.equal(app.get('set-location').disabled, false);
    await app.setLocation();
    assert.deepEqual(calls.at(-1), ['/set_location', {lat: 0, lng: -74.51}]);
    await app.disconnectDevice();
    app.setCoordinates(40, 30);
    assert.equal(app.get('set-location').disabled, true);
    assert.equal(app.get('stop-location').disabled, true);
});

test('simulation failures are visible and require reconnecting', async () => {
    const app = controls(url => url === '/connect_device'
        ? Response.json({connected: true, ios_version: '27.3.1'})
        : Response.json({error: 'Device offline'}, {status: 503}));
    await app.connectDevice();
    app.setCoordinates(10, 20);
    await app.setLocation();
    assert.match(app.get('device-status').textContent, /Device offline/);
    assert.equal(app.get('set-location').disabled, true);
    assert.equal(app.get('connect').disabled, false);
});

test('setup requires USB and confirmation, then unlocks Refresh', async () => {
    const calls = [];
    const app = controls((path, options) => {
        calls.push([path, JSON.parse(options.body)]);
        return Response.json({wifi: true});
    });
    app.window = {confirm: () => false};
    app.updateControls();
    assert.equal(app.get('setup-wifi').hidden, false);
    await app.setupWifi();
    assert.equal(calls.length, 0);
    app.window.confirm = () => true;
    const setup = app.setupWifi();
    assert.equal(app.get('connect').disabled, true);
    assert.equal(app.get('refresh').disabled, true);
    await app.connectDevice();
    await setup;
    assert.deepEqual(calls, [['/setup_wifi', {udid: 'test', connType: 'USB'}]]);
    assert.match(app.get('device-status').textContent, /Unplug USB/);
    assert.equal(app.get('refresh').disabled, false);
});

test('Wi-Fi selection uses the advertised transport without changing settings', async () => {
    for (const transport of ['Network', 'Bonjour', 'Remote', 'Manual']) {
        const calls = [];
        const app = controls((path, options) => {
            calls.push([path, JSON.parse(options.body)]);
            return Response.json({connected: true, ios_version: '27.3.1', transport});
        });
        app.get('device').value = JSON.stringify({Identifier: 'test', ConnectionType: transport});
        app.updateControls();
        assert.equal(app.get('setup-wifi').hidden, true);
        await app.setupWifi();
        await app.connectDevice();
        assert.deepEqual(calls, [['/connect_device', {udid: 'test', connType: transport}]]);
        assert.match(app.get('device-status').textContent, /Wi-Fi/);
        app.setCoordinates(1, 2);
        assert.equal(app.get('set-location').disabled, false);
    }
});
