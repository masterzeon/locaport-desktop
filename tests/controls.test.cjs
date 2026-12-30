// Run with node --test tests/controls.test.cjs. No browser or device required.
const assert = require('node:assert/strict');
const test = require('node:test');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');

function controls(fetch) {
    const elements = {};
    const document = {
        documentElement: {hasAttribute: () => false},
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

test('embedded requests preserve backend error status for non-JSON errors', async () => {
    const app = controls(() => new Response('Too large', {headers: {'X-LocaPort-Status': '413'}}));
    await assert.rejects(app.requestDevice('/set_location', {}), /Device request failed/);
});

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

test('a wireless pairing warning links to Developer Mode setup', async () => {
    const app = controls(() => Response.json({wifi: true, warning: 'Developer pairing unavailable'}));
    app.window = {confirm: () => true};
    await app.setupWifi();
    assert.equal(app.get('developer-help').hidden, false);
    app.statusMessage('Connected');
    assert.equal(app.get('developer-help').hidden, true);
});

test('only device commands carry the current session and a stale tab stops', async () => {
    const calls = [];
    const app = controls((path, options) => {
        const session = options.headers['X-LocaPort-Session'];
        calls.push([path, session]);
        if (path === '/connect_device') return Response.json({connected: true},
            {headers: {'X-LocaPort-Session': 'first'}});
        if (path === '/set_location') return Response.json({
            session_changed: true, error: 'The device session changed. Refresh and reconnect.'
        }, {status: 409});
        return Response.json({});
    });
    await app.connectDevice();
    await app.requestDevice('/api/fuel/search', {});
    app.setCoordinates(1, 2);
    await app.setLocation();
    await app.setLocation();
    assert.deepEqual(calls, [['/connect_device', undefined], ['/api/fuel/search', undefined],
        ['/set_location', 'first']]);
    assert.equal(app.get('device-status').textContent,
        'Simulation failed. The device session changed. Refresh and reconnect.');
    assert.equal(app.get('set-location').disabled, true);
    assert.equal(app.get('connection-state').textContent, 'Disconnected');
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

function tracks() {
    const ctx = controls(() => Response.json({}));
    for (const file of ['map.js', 'vendor/saxes/saxes.js', 'tracks.js']) {
        vm.runInContext(fs.readFileSync(path.join(__dirname, '../src/static', file), 'utf8'), ctx);
    }
    return ctx;
}

test('GPX imports waypoints, routes and tracks without a DOM parser', () => {
    const app = tracks();
    const result = app.parseFile(`<?xml version="1.0"?>
        <gpx xmlns="http://www.topografix.com/GPX/1/1" xmlns:extra="urn:extra">
            <wpt lat="-42" lon="90"><name>North &amp; South</name><desc>Park</desc></wpt>
            <rte><rtept lat="1" lon="0"/></rte>
            <trk><trkseg><trkpt lat="3" lon="-2"/></trkseg></trk>
            <extensions><wpt lat="6" lon="7"/></extensions>
            <extra:wpt lat="4" lon="5"/>
        </gpx>`);
    assert.deepEqual(JSON.parse(JSON.stringify(result)), {
        points: [{lat: -42, lng: 90, name: 'North & South', description: 'Park'}],
        path: [[1, 0], [3, -2]]
    });
});

test('KML keeps late labels and CDATA as text and supports mixed geometry', () => {
    const app = tracks();
    const result = app.parseFile(`<k:kml xmlns:k="http://www.opengis.net/kml/2.2">
        <k:Document><k:Folder><k:Placemark><k:MultiGeometry>
            <k:Point><k:coordinates>90,-42,0</k:coordinates></k:Point>
            <k:LineString><k:coordinates>0,1,0 -2,3,0</k:coordinates></k:LineString>
        </k:MultiGeometry><k:name>&lt;b&gt;North&lt;/b&gt;</k:name>
        <k:description><![CDATA[<i>Park</i>]]></k:description>
        </k:Placemark></k:Folder></k:Document></k:kml>`);
    assert.deepEqual(JSON.parse(JSON.stringify(result)), {
        points: [{lat: -42, lng: 90, name: '<b>North</b>', description: '<i>Park</i>'}],
        path: [[1, 0], [3, -2]]
    });
});

test('XML imports reject unrelated documents, malformed data and excessive nesting', () => {
    const app = tracks();
    const point = '<wpt lat="1" lon="2"/>';
    for (const xml of [
        `<html>${point}</html>`, `<gpx>${point}</kml>`,
        '<kml><Point><coordinates>1<other/>2,3</coordinates></Point></kml>',
        `<gpx>${point}&unknown;</gpx>`, `<gpx>${point}${'<x>'.repeat(64)}${'</x>'.repeat(64)}</gpx>`
    ]) assert.throws(() => app.parseFile(xml), /Check the GPX or KML file/);
    assert.throws(() => app.parseFile('<gpx><wpt lat="" lon="2"/></gpx>'), /Missing coordinates/);
    assert.throws(() => app.parseFile('<gpx><wpt lat="91" lon="2"/></gpx>'), /invalid coordinates/);
    assert.throws(() => app.parseFile(`<gpx>${point.repeat(501)}</gpx>`), /500 saved/);
    const coords = '0,1 '.repeat(25001);
    assert.throws(() => app.parseFile(`<kml><LineString><coordinates>${coords}</coordinates></LineString></kml>`), /25,000/);
});

test('GeoJSON points retain labels as data and use longitude first', () => {
    const app = tracks();
    const file = JSON.stringify({type: 'FeatureCollection', features: [
        {type: 'Feature', geometry: {type: 'Point', coordinates: [90, -42]},
            properties: {name: 'North <Park>', description: 'A & B'}},
        {type: 'Feature', geometry: {type: 'LineString', coordinates: [[0, 1], [-2, 3]]}}
    ]});
    const result = app.parseFile(file);
    assert.deepEqual(JSON.parse(JSON.stringify(result)), {
        points: [{lat: -42, lng: 90, name: 'North <Park>', description: 'A & B'}],
        path: [[1, 0], [3, -2]]
    });
});

test('imports reject invalid points, unsupported declarations and overlong tracks', () => {
    const app = tracks();
    for (const coords of [[2, 91], [181, 2], [false, null], ['', 0]]) {
        assert.throws(() => app.parseFile(JSON.stringify({type: 'Point', coordinates: coords})), /invalid coordinates/);
    }
    assert.throws(() => app.parseFile('<!DOCTYPE gpx><gpx/>'), /Unsupported/);
    const big = Array(25001).fill([1, 2]);
    assert.throws(() => app.parseFile(JSON.stringify({type: 'LineString', coordinates: big})), /25,000/);
});

test('route interpolation skips duplicate points and takes the short path across the date line', () => {
    const app = tracks();
    const path = [[0, 179], [0, 179], [2, -179], [5, -176]];
    const meters = [0, 0, 100, 250];
    assert.deepEqual([...app.routePoint(path, meters, 0)], [0, 179]);
    assert.deepEqual([...app.routePoint(path, meters, 50)], [1, -180]);
    assert.deepEqual([...app.routePoint(path, meters, 300)], [5, -176]);
});

function measurements() {
    const ctx = vm.createContext({}, {codeGeneration: {strings: false, wasm: false}});
    for (const file of ['vendor/country-coder/country-coder.iife.js', 'units.js']) {
        vm.runInContext(fs.readFileSync(path.join(__dirname, '../src/static', file), 'utf8'), ctx);
    }
    return ctx;
}

test('offline road standards distinguish countries and their territories', () => {
    const {countryCoder, roadUnits} = measurements();
    const places = [
        [-74, 40.73, 'US', 'mph'], [-79.38, 43.65, 'CA', 'km/h'],
        [-.128, 51.507, 'GB', 'mph'], [-6.26, 53.35, 'IE', 'km/h'],
        [-66.1, 18.47, 'PR', 'mph'], [-64.7, 32.3, 'BM', 'km/h'],
        [-5.35, 36.14, 'GI', 'km/h'], [-88.19, 17.5, 'BZ', 'mph'],
        [151.2, -33.86, 'AU', 'km/h'], [139.7, 35.67, 'JP', 'km/h'],
        [18.42, -33.94, 'ZA', 'km/h'], [144.75, 13.475, 'GU', 'mph']
    ];
    for (const [lng, lat, code, speed] of places) {
        const point = [lng, lat];
        const country = countryCoder.iso1A2Code(point, {level: 'territory'});
        assert.equal(country, code);
        const local = roadUnits(country, countryCoder.roadSpeedUnit(point), 'auto');
        assert.equal(local.speed, speed, country);
        assert.equal(local.miles, speed === 'mph' && country !== 'PR', country);
        assert.equal(roadUnits(country, speed, 'metric').speed, 'km/h');
        for (const mode of ['us', 'imperial']) {
            assert.equal(roadUnits(country, speed, mode).speed, 'mph');
            assert.equal(roadUnits(country, speed, mode).miles, true);
        }
    }
});

test('prices convert the denominator and preserve native sales units in Auto', () => {
    const {fuelRate} = measurements();
    function check(price, unit, preference, amount, measure) {
        const result = fuelRate(price, unit, preference);
        assert.equal(result.unit, measure);
        assert.ok(Math.abs(result.price - amount) < 1e-9);
    }
    check(1.49, 'L', 'auto', 1.49, 'L');
    check(3, 'US gal', 'auto', 3, 'US gal');
    check(1, 'L', 'us', 3.785411784, 'US gal');
    check(1, 'L', 'imperial', 4.54609, 'imp gal');
    check(3.785411784, 'US gal', 'metric', 1, 'L');
    check(4.54609, 'imp gal', 'us', 3.785411784, 'US gal');
    check(1, 'kg', 'us', .45359237, 'lb');
    check(1, 'm³', 'imperial', .028316846592, 'ft³');
    check(1, 'kg', 'metric', 1, 'kg');
});
