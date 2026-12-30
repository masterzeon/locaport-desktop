// Only a validated station report can set a point. Averages just pan the map.
'use strict';

function initializeFuel() {
    const dialog = element('fuel-dialog');
    const countries = element('fuelCountry');
    const regions = element('fuelRegion');
    const metros = element('fuelMetro');
    const grades = element('fuelType');
    const border = element('fuel-border');
    const borderOptions = element('border-options');
    const conversion = element('fuel-conversion');
    const result = element('fuel-result');
    const detail = element('fuel-detail');
    const action = element('select-fuel');
    const stations = element('fuelStation');
    const cityField = element('fuel-city');
    const match = element('fuel-match');
    const radius = element('fuel-radius');
    const radiusUnit = element('radius-unit');
    const radiusReset = element('radius-reset');
    const areaHint = element('fuel-area');
    const stationCount = element('station-count');
    const filter = element('station-filter');
    const prices = initializeFuelDisplay(keep => {
        if (stations.options.length) stationList(keep);
        else display();
    });
    const tabs = document.querySelectorAll('[data-fuel]');
    const labels = {
        gasoline: 'Gasoline / petrol', gasoline_regular: 'Regular gasoline',
        gasoline_premium: 'Premium gasoline', gasoline_super: 'Super gasoline',
        diesel: 'Diesel', diesel_regular: 'Regular diesel', diesel_premium: 'Premium diesel',
        lpg: 'LPG', cng: 'CNG', kerosene: 'Kerosene', e85: 'E85'
    };
    const byName = (a, b) => a.name.localeCompare(b.name);
    const selected = select => select.selectedOptions[0]?.record;
    let generation = 0;
    let mode, radiusKm, searchCenter, reports = [], imported = {};
    let lastArea, miles, defaultKm, maximumKm, pending;
    let editingRadius = false, manualRadiusUnit = false;
    let stationQuery = '', lastAverage;
    const origin = element('fuel-origin');
    const marketLabel = element('fuel-market');
    const countryLabel = code => typeof Intl.DisplayNames === 'function'
        ? new Intl.DisplayNames(undefined, {type: 'region'}).of(code) : code;
    const factor = () => miles ? KM_PER_MILE : 1;

    // Keep the exact distance internally across changes of display units.
    function showRadius() {
        editingRadius = false;
        radiusUnit.value = miles ? 'mi' : 'km';
        radius.min = miles ? 0.0062 : 0.01;
        radius.max = Math.floor(maximumKm / factor() * 10000) / 10000;
        radius.value = Math.min(+radius.max, +(radiusKm / factor()).toFixed(radiusKm === defaultKm ? 2 : 4));
        radiusReset.disabled = radiusKm === defaultKm;
        radiusReset.title = 'Reset to ' + (miles ? '60 mi' : '96.56 km');
    }

    function changeRadius(km) {
        radiusKm = km;
        showRadius();
        if (mode === 'file') chooseStations(true);
        else if (searchCenter) loadNearby(searchCenter);
    }
    const isUS = () => countries.value === 'US';
    const citySearch = () => ['US', 'CA'].includes(countries.value);
    const zipFilter = () => mode === 'stations' && countries.value === 'US' &&
        /^\d{5}(-\d{4})?$/.test(filter.value.trim());

    function selectedLocation() {
        const point = parsePoint(element('coordinates').value);
        if (!point) return null;
        const code = globalThis.countryCoder?.iso1A2Code([point.lng, point.lat], {level: 'territory'});
        return code === countries.value ? point : null;
    }

    function distanceText(row) {
        if (!Number.isFinite(row.distance)) return '';
        return miles ? (row.distance / KM_PER_MILE).toFixed(1) + ' mi' :
            row.distance.toFixed(1) + ' km';
    }

    function option(parent, name, code, record) {
        const item = new Option(name, code);
        item.record = record;
        parent.append(item);
    }

    function clearPrice(message) {
        action.disabled = true;
        stations.replaceChildren();
        element('fuel-stations').hidden = true;
        result.textContent = message;
        detail.textContent = '';
        conversion.hidden = true;
        stationCount.textContent = '';
    }

    function reset(message) {
        clearPrice(message);
        element('fuel-range').hidden = radius.disabled = true;
        reports = [];
        searchCenter = null;
        borderOptions.hidden = true;
        border.value = 'auto';
        areaHint.textContent = '';
        origin.hidden = true;
        filter.value = '';
        filter.placeholder = 'Name, city or postcode';
        element('fuel-filter').hidden = true;
        for (const select of [regions, metros, grades]) select.replaceChildren();
        for (const id of ['fuel-regions', 'fuel-metros', 'fuel-types', 'fuel-nearby',
            'station-source', 'fuel-source']) element(id).hidden = true;
    }

    function display() {
        const area = mode === 'averages';
        const row = area ? selected(metros) || selected(regions) : selected(stations);
        const price = area ? row?.prices[grades.value] : row;
        prices.labels(countries.value, price);
        if (!price) return;
        const shown = prices.describe(price, countries.value);
        result.textContent = shown.text;
        conversion.hidden = !shown.note;
        conversion.textContent = shown.note;
        const scope = selected(metros) ? 'Metro' : row === selected(countries) ? 'National' : 'Regional';
        const location = area ? [scope + ' average'] : [row.name, row.address, row.region];
        detail.textContent = [...location, distanceText(row), row.source, row.date,
            row.country && row.country !== countries.value ? row.country : '',
            row.localGrade && row.localGrade !== row.grade ? row.localGrade : '',
            row.stale ? 'Older report' : !area && !row.date ? 'Date unknown' : ''].filter(Boolean).join(' · ');
        action.disabled = area ? !map : !validPoint(row.lat, row.lng);
    }

    function setGrades(keys, preferred) {
        grades.replaceChildren();
        for (const key of keys.sort()) {
            const label = mode === 'averages' && Object.hasOwn(labels, key) ? labels[key] : key;
            grades.add(new Option(label, key));
        }
        if (keys.includes(preferred)) grades.value = preferred;
        element('fuel-types').hidden = false;
        display();
    }

    function areaGrades() {
        const row = selected(metros) || selected(regions);
        const keys = Object.keys(row.prices);
        setGrades(keys, keys.includes(grades.value) ? grades.value : 'gasoline');
    }

    function areaMetros() {
        const row = selected(regions);
        metros.replaceChildren();
        element('fuel-metros').hidden = !row.metros?.length;
        if (row.metros?.length) {
            metros.add(new Option('All metro areas', ''));
            for (const city of row.metros.sort(byName)) option(metros, city.name, city.code, city);
        }
        areaGrades();
    }

    function matchingRegion() {
        return reports.filter(row => !regions.value || row.region === regions.value);
    }

    function stationList(keepSelection = false) {
        const previous = keepSelection === true && selected(stations);
        let query = filter.value.trim().toLocaleLowerCase();
        if (zipFilter()) {
            if (isUS() && query.slice(0, 5) === searchCenter?.postcode) query = '';
            else return clearPrice('Press Enter to search near ZIP ' + query + '.');
        }
        clearPrice(query ? 'No stations match this filter.' : 'No reports for this grade. Try another grade or location.');
        const grade = grades.value;
        const market = countries.value;
        const rows = matchingRegion().filter(row => row.grade === grade && (!query ||
            [row.name, row.address, row.region, row.country].join(' ').toLocaleLowerCase().includes(query)));
        if (!rows.length) return;
        const shown = new Map(rows.map(row => [row, prices.describe(row, market)]));
        const group = row => shown.get(row).currency + shown.get(row).unit;
        rows.sort((a, b) => group(a).localeCompare(group(b)) ||
            shown.get(a).price - shown.get(b).price || (a.distance ?? 0) - (b.distance ?? 0) || byName(a, b));
        const choices = document.createDocumentFragment();
        for (const [index, row] of rows.entries()) {
            const label = [shown.get(row).text, distanceText(row), row.name,
                row.stale ? 'Older report' : '', row.address, row.region];
            option(choices, label.filter(Boolean).join(' · '), String(index), row);
        }
        stations.append(choices);
        const grouped = group(rows[0]) !== group(rows.at(-1));
        stationCount.textContent = '· ' + rows.length +
            (grouped ? ' · lowest by currency and unit' : ' · cheapest first');
        if (rows.includes(previous)) stations.selectedIndex = rows.indexOf(previous);
        element('fuel-stations').hidden = false;
        display();
    }

    function stationGrades(preferred = grades.value) {
        const keys = [...new Set(matchingRegion().map(row => row.grade))];
        setGrades(keys, keys.includes(preferred) ? preferred : 'Regular');
        stationList();
    }

    function resetNearby(message) {
        reports = [];
        filter.value = '';
        element('fuel-filter').hidden = true;
        areaHint.textContent = '';
        clearPrice(message);
    }

    async function loadNearby(center) {
        if (!radius.reportValidity() || pending === generation) return;
        const id = pending = ++generation;
        searchCenter = center;
        resetNearby('Looking for stations…');
        try {
            const data = await requestDevice('/api/fuel/search',
                {...center, country: countries.value, grade: grades.value, radiusKm, borderMode: border.value, includeRates: true});
            if (id !== generation) return;
            prices.setRates(data.fx);
            reports = data.rows;
            const scope = data.border;
            borderOptions.hidden = !scope?.nearby.length;
            if (scope) {
                const list = codes => codes.length > 1 ? codes.join(', ') : codes.length ? countryLabel(codes[0]) : '';
                const automatic = list(scope.automatic) || 'This country only';
                border.options[0].textContent = 'Auto · ' + automatic;
                border.options[1].textContent = 'Include · ' + list(scope.nearby);
                border.title = 'Countries in range · ' + scope.nearby.map(code => countryLabel(code)).join(', ');
            }
            // Local file contents never leave the app. Match by the same
            // country, grade and radius rules as the online reports.
            if (map) {
                const seen = new Set(reports.map(row => [row.lat, row.lng, row.name].join('|')));
                for (const country of [countries.value, ...(scope?.included || [])]) {
                    const grade = scope ? scope.grades[country] : grades.value;
                    for (const row of imported[country]?.rows || []) {
                        if (row.grade !== grade) continue;
                        if (country === 'GB' && scope?.northernIrelandOnly &&
                            !globalThis.countryCoder?.isIn([row.lng, row.lat], 'GB-NIR')) continue;
                        const distance = map.distance(center, row) / 1000;
                        const key = [row.lat, row.lng, row.name].join('|');
                        if (distance <= radiusKm && !seen.has(key)) {
                            reports.push({...row, country, distance, source: 'Local CSV',
                                grade: grades.value, localGrade: grade, local: row});
                            seen.add(key);
                        }
                    }
                }
            }
            const place = [center.city, center.state].filter(Boolean).join(', ');
            const label = [place, center.postcode].filter(Boolean).join(' ');
            let note = 'Prices depend on local reporting.';
            if (data.failed.length) note = 'Unavailable · ' + data.failed.join(', ');
            else if (citySearch() && !data.sources.includes('HERE')) {
                note = data.cityPrices ? 'City listings and nearby reports may be incomplete.' : 'Limited local coverage.';
            } else if (countries.value === 'JP' && !data.sources.includes('HERE')) {
                note = 'Limited coverage. Check report dates.';
            } else if (reports.length && reports.every(row => row.source === 'Club Gas Prices')) {
                note = 'Limited local coverage. Only club stations reported this grade.';
            }
            const missing = data.missing?.filter(code => !reports.some(row => row.country === code));
            if (missing?.length) note = 'No reports for this grade in ' + missing.join(', ') + '.';
            areaHint.textContent = [label, note].filter(Boolean).join(' · ');
            filter.placeholder = 'Station name or street';
            element('fuel-filter').hidden = reports.length === 0;
            stationList();
        } catch {
            if (id === generation) clearPrice('Station search unavailable. Try again.');
        } finally {
            if (id === pending) pending = undefined;
        }
    }

    async function findNearby(query) {
        if (!radius.reportValidity()) return;
        cancelSearch();
        const id = ++generation;
        searchCenter = null;
        resetNearby('Finding location…');
        const point = parsePoint(query);

        stationQuery = point ? query : '';
        borderOptions.hidden = true;
        border.value = 'auto';
        marketLabel.textContent = 'Locating…';
        let center = point;
        let area = point && [selectedAddress, lastArea].find(item =>
            item?.lat === point.lat && item.lng === point.lng);
        renderPlace(match, null);
        if (!point) {
            if (!isPostalCode(query) && !/\p{L}/u.test(query)) {
                marketLabel.textContent = 'Unknown';
                return clearPrice('Check the latitude and longitude.');
            }
            area = await lookup(query);
            if (id !== generation) return;
            if (area === null) {
                marketLabel.textContent = 'Auto-detect';
                return clearPrice('Press Enter to choose a place.');
            }
            if (!area) {
                marketLabel.textContent = 'Unknown';
                return clearPrice('Location unavailable. Include a city and country, or enter coordinates.');
            }
            center = {lat: area.lat, lng: area.lng};
            // Returning from another tab should reuse the selected branch.
            stationQuery = center.lat + ', ' + center.lng;
            lastArea = area;
        }
        if (area?.name || area?.display_name) renderPlace(match, area, !point);
        let address = area?.address;
        const code = (/^[a-z]{2}$/i.test(address?.country_code) && address.country_code.toUpperCase()) ||
            globalThis.countryCoder?.iso1A2Code([center.lng, center.lat], {level: 'territory'});
        if (!code || ![...countries.options].some(item => item.value === code)) {
            countries.value = '';
            marketLabel.textContent = code ? countryLabel(code) : 'Unknown';
            element('fuel-types').hidden = true;
            return clearPrice('No station feed for this location. Try Local CSV.');
        }
        const same = code === countries.value;
        countries.value = code;
        const country = selected(countries);
        marketLabel.textContent = country.name;
        updateLocationPrompt(code, true);
        if (!manualRadiusUnit) {
            miles = marketMiles(code);
            showRadius();
        }
        const grade = same && grades.value || country.defaultGrade;
        grades.replaceChildren();
        for (const [key, name] of Object.entries(country.grades)) grades.add(new Option(name, key));
        if (Object.hasOwn(country.grades, grade)) grades.value = grade;
        element('fuel-types').hidden = false;
        display();
        if (point && citySearch() && !address) {
            address = (await lookup('', countries.value, point))?.address;
            if (id !== generation) return;
        }
        if (citySearch() && address?.country_code === code.toLowerCase()) {
            lastArea = {...area, ...center, address};
            center.city = address.city || address.town || address.village || address.municipality;
            center.state = address['ISO3166-2-lvl4']?.split('-')[1];
            center.postcode = address.postcode;
            if (!center.state) delete center.city;
        }
        return loadNearby(center);
    }

    function marketMiles(code) {
        const speed = (code && globalThis.countryCoder?.roadSpeedUnit(code)) ||
            (['US', 'GB'].includes(code) ? 'mph' : 'km/h');
        return roadUnits(code, speed, unitPreference).miles;
    }

    async function startSearch(id, locating) {
        const local = roadCountry || countries.dataset.country;
        countries.selectedIndex = -1;
        if (!manualRadiusUnit) miles = marketMiles(local);
        origin.hidden = element('fuel-range').hidden = radius.disabled = false;
        marketLabel.textContent = 'Auto-detect';
        showRadius();
        updateLocationPrompt(local, true);
        element('fuel-nearby').hidden = element('station-source').hidden = false;
        if (locating) {
            // The menu can open before the operating system returns a fix.
            // Never send an old pin or replace a query typed in the meantime.
            element('fuel-point').hidden = true;
            cityField.value = stationQuery = '';
            clearPrice(findingLocation);
            const point = await locating;
            if (id !== generation || !dialog.open) return;
            stationQuery = point || '';
        }
        element('fuel-point').hidden = !parsePoint(element('coordinates').value);
        cityField.value = stationQuery;
        if (stationQuery && prices.autoSearch()) findNearby(stationQuery);
        else if (stationQuery) clearPrice('Press Enter to search this location online.');
        else clearPrice('Enter a location or business name to find stations.');
    }

    function chooseStations(keepUnit = false) {
        const oldGrade = grades.value;
        generation++;
        reset('');
        const country = selected(countries);
        const point = selectedLocation();
        if (!keepUnit) miles = marketMiles(country.code);
        if (point && map && radiusKm) {
            element('fuel-range').hidden = radius.disabled = false;
            showRadius();
        }
        // User imports stay local. Apply the same radius when a point is set.
        const rows = country.rows;
        reports = point && map ? rows.map(row => ({
            ...row, distance: map.distance(point, row) / 1000
        })).filter(row => row.distance <= radiusKm) : rows;
        if (!reports.length) return clearPrice('No imported prices within the search radius.');
        element('fuel-filter').hidden = false;
        const codes = [...new Set(reports.map(row => row.region).filter(Boolean))].sort();
        regions.add(new Option('All regions', ''));
        for (const code of codes) regions.add(new Option(code, code));
        element('fuel-regions').hidden = codes.length < 2;
        stationGrades(keepUnit ? oldGrade : '');
    }

    function chooseCountry() {
        const country = selected(countries);
        if (mode === 'averages') {
            lastAverage = country.code;
            reset('');
            element('fuel-source').hidden = false;
            option(regions, 'National average', country.code, country);
            for (const row of country.regions.sort(byName)) option(regions, row.name, row.code, row);
            element('fuel-regions').hidden = regions.options.length < 2;
            areaMetros();
            return;
        }
        chooseStations();
    }

    async function chooseMode(next, file) {
        cancelSearch();
        renderPlace(match, null);
        const id = ++generation;
        const locating = next === 'stations' && pendingPosition?.result;
        mode = next;
        for (const tab of tabs) tab.setAttribute('aria-pressed', String(tab.dataset.fuel === mode));
        const point = parsePoint(element('coordinates').value);
        const pointCountry = point && globalThis.countryCoder?.iso1A2Code([point.lng, point.lat], {level: 'territory'});
        let preferred = (next === 'averages' && lastAverage) || pointCountry || countries.value || roadCountry || countries.dataset.country;
        if (!preferred) {
            try { preferred = new Intl.Locale(navigator.language).region; } catch { /* Pick manually. */ }
        }
        action.textContent = mode === 'averages' ? 'View area on map' : 'Show station on map';
        reset('Loading prices…');
        countries.replaceChildren();
        element('fuel-import').hidden = mode !== 'file';
        element('fuel-countries').hidden = true;
        let data;
        try {
            if (mode === 'file') {
                if (file) {
                    if (file.size > 4194304) return clearPrice('Choose a CSV smaller than 4 MB.');
                    const response = await fetch('/api/fuel/import', {
                        method: 'POST', headers: {'Content-Type': 'text/csv'}, body: await file.arrayBuffer()
                    });
                    if (id !== generation) return;
                    if (!requestSucceeded(response)) return clearPrice('No valid stations. Check the CSV template.');
                    const parsed = await response.json();
                    if (id !== generation) return;
                    imported = parsed;
                }
                data = imported;
            } else if (mode === 'averages') {
                data = await requestDevice('/api/fuel/prices');
            } else {
                const catalog = await requestDevice('/api/fuel/markets');
                if (id !== generation) return;
                data = catalog.countries;
                prices.setCurrencies(catalog.currencies);
                defaultKm = catalog.radiusKm;
                maximumKm = catalog.maxRadiusKm;
                radiusKm ??= defaultKm;
            }
        } catch {
            if (id === generation) clearPrice('Prices unavailable. Please try again.');
            return;
        }
        if (id !== generation || !dialog.open) return;
        const rows = Object.values(data).sort(byName);
        if (!rows.length) return clearPrice(mode === 'file' ? 'Choose a station CSV.' : 'Prices unavailable.');
        for (const row of rows) option(countries, row.name, row.code, row);
        if (mode === 'stations') {
            countries.disabled = true;
            await startSearch(id, locating);
            return;
        }
        prices.loadRates();
        countries.disabled = element('fuel-countries').hidden = false;
        if (Object.hasOwn(data, preferred)) countries.value = preferred;
        else if (rows.length > 1) {
            countries.prepend(new Option('Select a country', ''));
            countries.selectedIndex = 0;
            countries.options[0].disabled = true;
            clearPrice('Select a country to see prices.');
            return;
        }
        chooseCountry();
    }

    element('fuel-nearby').addEventListener('submit', event => {
        event.preventDefault();
        const query = cityField.value.trim();
        if (!query || mode !== 'stations') return;
        if (editingRadius) {
            // Some browsers submit number fields before firing change.
            if (!radius.reportValidity()) return;
            radiusKm = radius.valueAsNumber * factor();
            showRadius();
        }
        if (searchCenter) loadNearby(searchCenter);
        else findNearby(query);
    });
    radius.addEventListener('input', () => {
        cancelSearch();
        editingRadius = true;
        generation++;
        radiusReset.disabled = false;
        resetNearby(radius.validity.valid ? 'Press Enter to update.' : 'Enter a radius from ' +
            radius.min + ' to ' + radius.max + ' ' + radiusUnit.value + '.');
    });
    radius.addEventListener('change', () => {
        if (editingRadius && radius.validity.valid) changeRadius(radius.valueAsNumber * factor());
    });
    radiusReset.addEventListener('click', () => {
        cancelSearch();
        generation++;
        changeRadius(defaultKm);
    });
    radiusUnit.addEventListener('change', () => {
        const invalid = !radius.validity.valid;
        manualRadiusUnit = true;
        miles = radiusUnit.value === 'mi';
        showRadius();
        if (invalid) changeRadius(radiusKm);
        else if (stations.options.length) stationList(true);
    });
    border.addEventListener('change', () => {
        generation++;
        if (searchCenter) loadNearby(searchCenter);
    });
    cityField.addEventListener('input', () => {
        cancelSearch();
        renderPlace(match, null);
        stationQuery = '';
        marketLabel.textContent = 'Auto-detect';
        border.value = 'auto';
        borderOptions.hidden = true;
        generation++;
        searchCenter = null;
        resetNearby('Press Enter to search.');
    });
    element('fuel-point').addEventListener('click', () => {
        cityField.value = element('coordinates').value;
        findNearby(cityField.value);
    });

    action.addEventListener('click', async () => {
        if (mode !== 'averages') {
            const station = selected(stations);
            if (!station || !validPoint(station.lat, station.lng)) return;
            dialog.close();
            showView('point');
            selectPoint(station.lat, station.lng, true);
            return;
        }
        const country = selected(countries);
        const region = selected(regions);
        const city = selected(metros);
        dialog.close();
        // Composite metro labels such as Albany – Schenectady – Troy
        // describe several cities. Center the view on the first one.
        const place = city?.name.split(/\s+[–—-]\s+/)[0];
        const query = [place, region !== country && region.name, country.name].filter(Boolean).join(', ');
        const area = await lookup(query, country.code);
        if (!area || !map) return;
        const box = area.boundingbox?.map(Number);
        if (box?.length === 4 && validPoint(box[0], box[2]) && validPoint(box[1], box[3])) {
            map.fitBounds([[box[0], box[2]], [box[1], box[3]]], {
                paddingTopLeft: [mapOffset() + 20, 72], paddingBottomRight: [50, 20], maxZoom: 13
            });
        } else centerPoint([area.lat, area.lng], city ? 11 : region !== country ? 7 : 5);
        mapNote('Showing the area for this average. Double-click to select a point.');
    });
    element('fuel-button').addEventListener('click', () => {
        stationQuery = '';
        manualRadiusUnit = false;
        const point = parsePoint(element('coordinates').value);
        if (point) stationQuery = element('coordinates').value;
        else if (map && map.getZoom() >= 10) {
            const center = visibleCenter();
            stationQuery = center.lat.toFixed(6) + ', ' + center.lng.toFixed(6);
        }
        prices.reset();
        dialog.showModal();
        chooseMode('stations');
    });
    for (const tab of tabs) tab.addEventListener('click', () => chooseMode(tab.dataset.fuel));
    element('fuel-file').addEventListener('change', event => {
        const file = event.target.files[0];
        if (file) chooseMode('file', file);
        event.target.value = '';
    });
    dialog.addEventListener('close', () => {
        if (dialog.open) return;
        if (mode === 'stations') cancelSearch();
        renderPlace(match, null);
        generation++;
        lastArea = null;
        stationQuery = cityField.value = filter.value = '';
        searchCenter = null;
        reports = [];
        areaHint.textContent = '';
        clearPrice('');
    });
    countries.addEventListener('change', chooseCountry);
    regions.addEventListener('change', () => mode === 'averages' ? areaMetros() : stationGrades());
    metros.addEventListener('change', areaGrades);
    grades.addEventListener('change', () => {
        if (mode === 'averages') display();
        else if (mode === 'file') stationList();
        else if (searchCenter) {
            generation++;
            loadNearby(searchCenter);
        }
    });
    filter.addEventListener('input', stationList);
    filter.addEventListener('keydown', event => {
        if (event.key !== 'Enter' || event.isComposing || !zipFilter()) return;
        event.preventDefault();
        cityField.value = filter.value.trim();
        findNearby(cityField.value);
    });
    stations.addEventListener('change', display);
}
