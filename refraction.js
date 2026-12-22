const controls = [
    '.stTabs [role="tablist"]',
    '.aw-mobile-nav',
    '[data-testid="stSelectbox"] [role="group"]:has(> [role="combobox"])',
    '[data-testid="stSelectboxVirtualDropdown"]',
    '[data-testid="stButtonGroup"] [role="radiogroup"]',
    '.st-key-aw_hour_preview [data-testid="stSlider"]',
].join(',');

const svgNS = 'http://www.w3.org/2000/svg';

function svgNode(doc, tag, attributes = {}) {
    const element = doc.createElementNS(svgNS, tag);
    for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
    return element;
}

// Sample further inward along the rounded rectangle's normal within its rim.
function displacement(doc, width, height, radius, rim) {
    const canvas = doc.createElement('canvas');
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext('2d');
    const map = ctx.createImageData(width, height);
    for (let y = 0; y < height; y++) {
        for (let x = 0; x < width; x++) {
            const cx = x + .5 - width / 2;
            const cy = y + .5 - height / 2;
            const dx = Math.abs(cx) - width / 2 + radius;
            const dy = Math.abs(cy) - height / 2 + radius;
            const cornerX = Math.max(0, dx);
            const cornerY = Math.max(0, dy);
            const corner = Math.hypot(cornerX, cornerY);
            const depth = radius - corner - Math.min(0, Math.max(dx, dy));
            const strength = (1 - Math.max(0, Math.min(1, depth / rim))) ** 2;
            const nx = corner ? cornerX / corner : Number(dx > dy);
            const ny = corner ? cornerY / corner : Number(dy >= dx);
            const pixel = (y * width + x) * 4;
            map.data[pixel] = 128 - 127 * Math.sign(cx) * nx * strength;
            map.data[pixel + 1] = 128 - 127 * Math.sign(cy) * ny * strength;
            map.data[pixel + 2] = 128;
            map.data[pixel + 3] = 255;
        }
    }
    ctx.putImageData(map, 0, 0);
    return canvas.toDataURL();
}

function mountNavigation(doc, view, { pages, metrics, hour_scenes }, navigate) {
    const nav = doc.createElement('nav');
    nav.className = 'aw-mobile-nav';
    nav.setAttribute('aria-label', 'Dashboard');
    const toggle = doc.createElement('button');
    toggle.type = 'button';
    toggle.className = 'aw-mobile-toggle';
    toggle.setAttribute('aria-controls', 'aw-mobile-pages');
    toggle.setAttribute('aria-expanded', 'false');
    const panel = doc.createElement('div');
    panel.id = 'aw-mobile-pages';
    panel.className = 'aw-mobile-pages';
    panel.hidden = true;
    nav.append(toggle, panel);

    function show(open) {
        panel.hidden = !open;
        toggle.setAttribute('aria-expanded', String(open));
    }

    const options = pages.map(({ name, icon }, index) => {
        const button = doc.createElement('button');
        button.type = 'button';
        button.textContent = name;
        button.dataset.awGlyph = icon;
        button.addEventListener('click', () => {
            show(false);
            toggle.focus({ preventScroll: true });
            if (index !== previousPage) navigate(index);
        });
        panel.append(button);
        return button;
    });
    toggle.addEventListener('click', () => show(panel.hidden));
    nav.addEventListener('keydown', event => {
        if (event.key !== 'Escape' || panel.hidden) return;
        event.preventDefault();
        show(false);
        toggle.focus({ preventScroll: true });
    });
    const dismiss = event => {
        if (!panel.hidden && !nav.contains(event.target)) show(false);
    };
    doc.addEventListener('pointerdown', dismiss);
    doc.addEventListener('focusin', dismiss);

    const drift = { All: 'tune', Data: 'database', Model: 'monitoring' };
    function markGlyph(element, value) {
        if (value) element.dataset.awGlyph = value;
        else delete element.dataset.awGlyph;
    }

    function syncControlGlyphs() {
        for (const input of doc.querySelectorAll('[data-testid="stSelectbox"] [role="combobox"]')) {
            markGlyph(input.parentElement, metrics[input.value]);
        }
        for (const option of doc.querySelectorAll('[data-testid="stSelectboxVirtualDropdown"] [role="option"]')) {
            markGlyph(option, metrics[option.textContent.trim()]);
        }
        for (const button of doc.querySelectorAll('[data-testid="stButtonGroup"] [role="radio"]')) {
            markGlyph(button, drift[button.textContent.trim()]);
        }
    }

    const previewSlider = '.st-key-aw_hour_preview input[type="range"]';
    // Retain decoded image references even when Streamlit replaces the forecast HTML.
    const artwork = new Map();
    function syncScene() {
        for (const image of doc.querySelectorAll('.aw-art img')) {
            if (!artwork.has(image.src)) {
                artwork.set(image.src, image);
                image.decode().catch(() => {});
            }
        }
        const slider = doc.querySelector(previewSlider);
        if (!slider || slider.disabled) return;
        const phase = hour_scenes[Number(slider.value)];
        const header = doc.querySelector('.aw-head');
        const hero = doc.querySelector('.aw-hero');
        if (!phase || !header || !hero) return;
        header.dataset.phase = phase;
        hero.dataset.scene = phase;
    }

    function tabs() {
        return doc.querySelector('.stTabs [role="tablist"]');
    }

    let previousPage = -1;
    function sync() {
        syncControlGlyphs();
        syncScene();
        const list = tabs();
        if (!list || list.children.length !== pages.length) return;
        if (list.nextElementSibling !== nav) list.after(nav);
        const items = Array.from(list.children);
        items.forEach((tab, index) => tab.setAttribute('aria-label', pages[index].name));
        const active = items.findIndex(tab => tab.getAttribute('aria-selected') === 'true');
        if (active < 0) return;
        if (active === previousPage) return;
        toggle.textContent = pages[active].name;
        toggle.dataset.awGlyph = pages[active].icon;
        toggle.setAttribute('aria-label', `Dashboard page: ${pages[active].name}`);
        options.forEach((button, index) => {
            if (index === active) button.setAttribute('aria-current', 'page');
            else button.removeAttribute('aria-current');
        });
        if (previousPage >= 0 && active !== previousPage) {
            doc.querySelector('[data-testid="stMain"]')?.scrollTo({ top: 0, behavior: 'instant' });
        }
        previousPage = active;
    }

    const observer = new view.MutationObserver(sync);
    observer.observe(doc.body, {
        childList: true, subtree: true, attributes: true, attributeFilter: ['aria-selected', 'aria-valuetext', 'disabled', 'value'],
    });
    function onInput(event) {
        if (event.target.matches(previewSlider)) syncScene();
        else syncControlGlyphs();
    }
    doc.addEventListener('input', onInput);
    sync();
    return () => {
        observer.disconnect();
        doc.removeEventListener('input', onInput);
        doc.removeEventListener('pointerdown', dismiss);
        doc.removeEventListener('focusin', dismiss);
        nav.remove();
    };
}

export default function ({ parentElement, data, setTriggerValue }) {
    const doc = parentElement.ownerDocument;
    const view = doc.defaultView;
    const removeNavigation = mountNavigation(doc, view, data, index => setTriggerValue('navigate', index));
    const chromium = view.navigator.userAgentData?.brands.some(({ brand }) => /Chromium/.test(brand));
    if (!chromium || !view.CSS.supports('backdrop-filter', 'url(#filter)')) return removeNavigation;

    const opaque = view.matchMedia('(prefers-reduced-transparency: reduce), (prefers-contrast: more)');
    const svg = svgNode(doc, 'svg', { width: 0, height: 0, 'aria-hidden': 'true' });
    svg.style.position = 'absolute';
    const defs = svgNode(doc, 'defs');
    svg.append(defs);
    doc.body.append(svg);
    const filters = new Map();
    let frame = 0;
    let count = 0;
    const prefix = 'aw-lens-' + view.crypto.randomUUID();

    const resize = new view.ResizeObserver(entries => {
        for (const { target } of entries) {
            const { width, height } = target.getBoundingClientRect();
            const w = Math.round(width);
            const h = Math.round(height);
            if (w < 8 || h < 8 || opaque.matches) continue;
            const filter = filters.get(target);
            if (!filter) continue;
            const r = Math.min(parseFloat(view.getComputedStyle(target).borderTopLeftRadius) || 16, w / 2, h / 2);
            const rim = Math.max(4, Math.min(15, r * .65, h * .28));
            filter.setAttribute('width', w);
            filter.setAttribute('height', h);
            filter.replaceChildren(
                svgNode(doc, 'feImage', {
                    href: displacement(doc, w, h, r, rim), x: 0, y: 0, width: w, height: h, result: 'rim',
                }),
                svgNode(doc, 'feDisplacementMap', {
                    in: 'SourceGraphic', in2: 'rim', scale: 2 * rim, xChannelSelector: 'R', yChannelSelector: 'G',
                }),
            );
            target.style.setProperty('--aw-lens', `url(#${filter.id})`);
        }
    });

    function reconcile() {
        frame = 0;
        const active = new Set(opaque.matches ? [] : doc.querySelectorAll(controls));
        for (const [element, filter] of filters) {
            if (active.has(element)) continue;
            resize.unobserve(element);
            element.style.removeProperty('--aw-lens');
            filter.remove();
            filters.delete(element);
        }
        for (const element of active) {
            if (filters.has(element)) continue;
            const filter = svgNode(doc, 'filter', {
                id: `${prefix}-${++count}`, x: 0, y: 0, filterUnits: 'userSpaceOnUse',
                'color-interpolation-filters': 'sRGB',
            });
            defs.append(filter);
            filters.set(element, filter);
            resize.observe(element);
        }
    }

    const observer = new view.MutationObserver(records => {
        if (!frame && records.some(record => !svg.contains(record.target))) {
            frame = view.requestAnimationFrame(reconcile);
        }
    });
    observer.observe(doc.body, { childList: true, subtree: true });
    opaque.addEventListener('change', reconcile);
    reconcile();
    return () => {
        observer.disconnect();
        resize.disconnect();
        view.cancelAnimationFrame(frame);
        opaque.removeEventListener('change', reconcile);
        removeNavigation();
        for (const element of filters.keys()) element.style.removeProperty('--aw-lens');
        svg.remove();
    };
}
