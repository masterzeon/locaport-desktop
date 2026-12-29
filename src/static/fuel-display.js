// Fuel preferences never change the units used for road speeds or distances.
'use strict';

function initializeFuelDisplay(refresh) {
    const currency = element('fuel-currency');
    const units = element('fuel-units');
    const settings = element('settings-dialog');
    const defaultMoney = element('default-currency');
    const defaultUnits = element('default-fuel-units');
    const autoSearch = element('auto-fuel-search');
    const defaults = {currency: 'auto', unit: 'auto', autoSearch: true};
    const unitNames = {metric: 'L', us: 'US gal', imperial: 'UK gal'};
    const money = new Intl.NumberFormat(undefined, {minimumFractionDigits: 2, maximumFractionDigits: 4});
    const minor = new Intl.NumberFormat(undefined, {minimumFractionDigits: 1, maximumFractionDigits: 3});
    const whole = new Intl.NumberFormat(undefined, {maximumFractionDigits: 2});
    const displayNames = typeof Intl.DisplayNames === 'function' ? new Intl.DisplayNames(undefined, {type: 'currency'}) : null;
    const storageKey = 'locaport-fuel-defaults';
    let currencies = {}, rates = {}, dates = {}, asOf, source, requestId = 0;

    try {
        const saved = JSON.parse(localStorage.getItem(storageKey));
        if (/^[A-Z]{3}$/.test(saved?.currency)) defaults.currency = saved.currency;
        if (Object.hasOwn(unitNames, saved?.unit)) defaults.unit = saved.unit;
        if (saved?.autoSearch === false) defaults.autoSearch = false;
    } catch { /* Preferences remain usable in this tab. */ }

    function choices() {
        const codes = new Set([...Object.keys(rates), ...Object.values(currencies),
            'USD', 'CAD', 'EUR', 'GBP', 'AUD', 'JPY', defaults.currency, currency.value]);
        for (const picker of [defaultMoney, currency]) {
            const value = picker.value;
            while (picker.options.length > (picker === currency ? 2 : 1)) picker.remove(picker.options.length - 1);
            for (const code of [...codes].sort()) {
                if (/^[A-Z]{3}$/.test(code)) picker.add(new Option(displayNames ? code + ' · ' + displayNames.of(code) : code, code));
            }
            picker.value = value;
        }
    }

    function setRates(data) {
        requestId++;
        rates = data?.rates || {};
        dates = data?.dates || {};
        // The whole search uses one quote. Format its time once, even
        // when a filter, unit or currency change redraws thousands of rows.
        asOf = data?.asOf ? new Date(data.asOf).toLocaleString(undefined,
            {dateStyle: 'medium', timeStyle: 'short'}) : '';
        source = data?.source;
        choices();
    }

    async function loadRates() {
        const id = ++requestId;
        const data = await requestDevice('/api/fuel/rates').catch(() => null);
        if (id !== requestId) return;
        setRates(data);
        refresh(true);
    }

    function openSettings() {
        defaultMoney.value = defaults.currency;
        defaultUnits.value = defaults.unit;
        autoSearch.checked = defaults.autoSearch;
        settings.showModal();
        if (!Object.keys(rates).length) loadRates();
    }

    function reset() {
        currency.value = units.value = 'default';
        currency.options[0].textContent = 'Default · ' + (defaults.currency === 'auto' ? 'Local' : defaults.currency);
        units.options[0].textContent = 'Default · ' + (unitNames[defaults.unit] || 'Local');
    }

    element('settings').addEventListener('click', openSettings);
    element('fuel-settings').addEventListener('click', openSettings);
    element('settings-form').addEventListener('submit', event => {
        event.preventDefault();
        defaults.currency = defaultMoney.value;
        defaults.unit = defaultUnits.value;
        defaults.autoSearch = autoSearch.checked;
        try { localStorage.setItem(storageKey, JSON.stringify(defaults)); } catch { /* Tab only. */ }
        settings.close();
        if (element('fuel-dialog').open) {
            reset();
            refresh(true);
        }
    });
    for (const picker of [currency, units]) picker.addEventListener('change', () => {
        refresh(true);
        if (!Object.keys(rates).length) loadRates();
    });

    const effectiveMoney = () => currency.value === 'default' ? defaults.currency : currency.value;
    const effectiveUnit = () => units.value === 'default' ? defaults.unit : units.value;

    function localUnit(code, row) {
        if (code === 'US') return 'us';
        if (currencies[code]) return 'metric';
        return row?.unit === 'US gal' ? 'us' : row?.unit === 'imp gal' ? 'imperial' : 'metric';
    }

    function labels(code, row) {
        const local = currencies[code] || row?.currency;
        const cur = effectiveMoney() === 'auto' ? local : effectiveMoney();
        const unit = effectiveUnit() === 'auto' ? localUnit(code, row) : effectiveUnit();
        for (const [picker, name, label] of [[currency, cur || 'Local', 'Currency'],
            [units, unitNames[unit], 'Price unit']]) {
            picker.parentElement.querySelector('span').textContent = name;
            picker.parentElement.title = label + ' · ' + picker.selectedOptions[0].textContent;
        }
    }

    function quote(row, code, native = false) {
        const local = native || effectiveMoney() === 'auto';
        const unit = native || effectiveUnit() === 'auto' ? localUnit(code, row) : effectiveUnit();
        const target = local ? currencies[code] || row.currency : effectiveMoney();
        // Prefer the original quote when the user chooses the seller's currency.
        const base = row.local?.currency === target ? row.local : row;
        const rate = fuelRate(base.price, base.unit, unit);
        const needsFx = base.currency !== target;
        const missing = needsFx && !(rates[target] && rates[base.currency]);
        const price = needsFx && !missing ? rate.price * rates[target] / rates[base.currency] : rate.price;
        const iso = missing ? base.currency : target;
        const converted = base.converted || (needsFx && !missing);
        let text = money.format(price) + ' ' + iso + '/' + rate.unit;
        if (local && !missing && rate.unit === 'L' && (native || effectiveUnit() === 'auto')) {
            if (['CA', 'AU', 'IE'].includes(code)) text = minor.format(price * 100) + ' ¢/L (' + iso + ')';
            if (code === 'GB') text = minor.format(price * 100) + ' p/L (GBP)';
            if (code === 'JP') text = whole.format(price) + ' JPY/L';
        }
        return {price, currency: iso, unit: rate.unit, missing, converted,
            text: (converted ? '≈ ' : '') + text};
    }

    function describe(row, code) {
        const standard = quote(row, code);
        const across = row.country && row.country !== code;
        const original = across ? quote(row.local || row, row.country, true) : null;
        const combined = original ? standard.text + ' · ' + original.text + ' · ' + row.country : standard.text;
        let note = '';
        if (standard.missing || original?.missing) note = 'Exchange rate unavailable. Showing reported currency.';
        else if (standard.converted || original?.converted) {
            const date = dates[standard.currency] || dates[row.local?.currency] || dates[row.currency];
            note = ['Approximate conversion', source, asOf || date].filter(Boolean).join(' · ');
        }
        return {...standard, text: combined, note};
    }

    choices();
    return {
        reset, labels, describe, setRates, loadRates,
        autoSearch: () => defaults.autoSearch,
        setCurrencies(data) { currencies = data || {}; choices(); }
    };
}
