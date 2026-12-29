// Apply the browser preference before the first paint. A manual override
// is stored only after a choice, so the old startup value cannot mask Auto.
'use strict';
(() => {
    const root = document.documentElement;
    const system = window.matchMedia?.('(prefers-color-scheme: dark)');
    let preference = 'auto';
    try {
        const saved = localStorage.getItem('locaport-theme');
        if (saved === 'dark' || saved === 'light') preference = saved;
    } catch { /* Storage can be disabled. */ }
    function apply() {
        root.dataset.theme = preference;
        const dark = preference === 'dark' || (preference === 'auto' && Boolean(system?.matches));
        root.classList.toggle('dark', dark);
    }
    apply();
    if (system?.addEventListener) system.addEventListener('change', apply);
    else system?.addListener?.(apply);
    document.addEventListener('DOMContentLoaded', () => {
        const select = document.getElementById('theme');
        if (!select) return;
        select.value = preference;
        select.addEventListener('change', () => {
            preference = select.value;
            apply();
            try { localStorage.setItem('locaport-theme', preference); } catch { /* Session only */ }
        });
    });
})();
