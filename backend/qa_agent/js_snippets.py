"""JavaScript we run *inside* the web page."""

INVENTORY_JS = r"""
() => {
  // --- small helpers ---------------------------------------------------

  // Is the element actually shown to the user?
  function isVisible(el) {
    const style = window.getComputedStyle(el);
    if (style.display === 'none') return false;
    if (style.visibility === 'hidden') return false;
    if (parseFloat(style.opacity) === 0) return false;
    const rect = el.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0;   // has real size
  }

  // Where the element sits on the whole page (not just the visible window).
  function boxOf(el) {
    const r = el.getBoundingClientRect();
    return {
      x: Math.round(r.left + window.scrollX),
      y: Math.round(r.top + window.scrollY),
      width: Math.round(r.width),
      height: Math.round(r.height)
    };
  }

  // Build a short CSS selector so Python can point back at this element.
  function selectorFor(el) {
    if (el.id) return '#' + CSS.escape(el.id);
    const parts = [];
    let node = el;
    // climb up at most 4 levels to keep the selector short
    while (node && node.nodeType === 1 && parts.length < 4) {
      let part = node.tagName.toLowerCase();
      const parent = node.parentElement;
      if (parent) {
        // if there are siblings of the same tag, add its position
        const sameTag = Array.from(parent.children)
          .filter(c => c.tagName === node.tagName);
        if (sameTag.length > 1) {
          part += ':nth-of-type(' + (sameTag.indexOf(node) + 1) + ')';
        }
      }
      parts.unshift(part);
      node = node.parentElement;
    }
    return parts.join(' > ');
  }

  // Clean, trimmed, shortened text of an element.
  function textOf(el) {
    const t = (el.innerText || el.textContent || '').trim();
    return t.replace(/\s+/g, ' ').slice(0, 120);
  }

  // --- collect LINKS ---------------------------------------------------
  const links = Array.from(document.querySelectorAll('a')).map((a, i) => ({
    index: i,
    selector: selectorFor(a),
    text: textOf(a),
    href: a.getAttribute('href'),      // the raw href, e.g. "/about"
    resolvedHref: a.href,              // the full URL the browser computed
    target: a.getAttribute('target'),
    rel: a.getAttribute('rel'),
    visible: isVisible(a),
    box: boxOf(a)
  }));

  // --- collect BUTTONS (real buttons + input buttons + role=button) ----
  const buttonEls = Array.from(document.querySelectorAll(
    "button, input[type=button], input[type=submit], [role=button]"
  ));
  const buttons = buttonEls.map((b, i) => ({
    index: i,
    selector: selectorFor(b),
    text: textOf(b) || b.value || b.getAttribute('aria-label') || '',
    type: b.getAttribute('type') || b.tagName.toLowerCase(),
    disabled: b.disabled === true || b.getAttribute('aria-disabled') === 'true',
    visible: isVisible(b),
    box: boxOf(b)
  }));

  // --- collect FORMS (and the fields inside each) ----------------------
  const forms = Array.from(document.querySelectorAll('form')).map((f, i) => {
    const fields = Array.from(f.querySelectorAll('input, select, textarea'))
      .map(el => ({
        name: el.getAttribute('name'),
        type: el.getAttribute('type') || el.tagName.toLowerCase(),
        required: el.required === true,
        placeholder: el.getAttribute('placeholder')
      }));
    return {
      index: i,
      selector: selectorFor(f),
      action: f.getAttribute('action'),
      method: (f.getAttribute('method') || 'get').toLowerCase(),
      fields: fields,
      submitCount: f.querySelectorAll("button, input[type=submit]").length
    };
  });

  // --- collect IMAGES --------------------------------------------------
  const images = Array.from(document.querySelectorAll('img')).map((img, i) => ({
    index: i,
    selector: selectorFor(img),
    src: img.getAttribute('src'),
    resolvedSrc: img.currentSrc || img.src,
    alt: img.getAttribute('alt'),
    hasAltAttr: img.hasAttribute('alt'),
    // naturalWidth = 0 means the image file failed to load (broken image)
    naturalWidth: img.naturalWidth,
    naturalHeight: img.naturalHeight,
    displayWidth: Math.round(img.getBoundingClientRect().width),
    displayHeight: Math.round(img.getBoundingClientRect().height),
    visible: isVisible(img),
    box: boxOf(img)
  }));

  // --- page structure --------------------------------------------------
  const headings = Array.from(
    document.querySelectorAll('h1,h2,h3,h4,h5,h6')
  ).map(h => ({ level: parseInt(h.tagName.substring(1), 10), text: textOf(h) }));

  const viewportMeta = document.querySelector('meta[name=viewport]');

  // --- the final object returned to Python -----------------------------
  return {
    url: location.href,
    title: document.title,
    lang: document.documentElement.getAttribute('lang'),
    hasViewportMeta: !!viewportMeta,
    viewportContent: viewportMeta ? viewportMeta.getAttribute('content') : null,
    scrollWidth: document.documentElement.scrollWidth,   // full content width
    innerWidth: window.innerWidth,                        // visible window width
    scrollHeight: document.documentElement.scrollHeight,
    innerHeight: window.innerHeight,
    headings: headings,
    links: links,
    buttons: buttons,
    forms: forms,
    images: images
  };
}
"""


OVERFLOW_JS = r"""
() => {
  function sel(el) {
    if (el.id) return el.tagName.toLowerCase() + '#' + el.id;
    let s = el.tagName.toLowerCase();
    if (el.classList.length) s += '.' + el.classList[0];
    return s;
  }
  const inner = window.innerWidth;                       // the window width
  const docW = document.documentElement.scrollWidth;     // the content width
  const offenders = [];
  if (docW > inner + 2) {                                 // content spills over
    const els = document.body ? document.body.querySelectorAll('*') : [];
    for (const el of els) {
      const r = el.getBoundingClientRect();
      if (r.width > 0 && r.height > 0 && r.right > inner + 2) {
        offenders.push({
          selector: sel(el),
          right: Math.round(r.right),
          width: Math.round(r.width),
          text: (el.innerText || '').trim().slice(0, 40)
        });
      }
    }
    offenders.sort((a, b) => b.right - a.right);          // worst first
  }
  return { inner, docW, overflow: Math.max(0, docW - inner),
           offenders: offenders.slice(0, 5) };
}
"""


BOXES_JS = r"""
() => {
  function sel(el) {
    if (el.id) return el.tagName.toLowerCase() + '#' + el.id;
    let s = el.tagName.toLowerCase();
    if (el.classList.length) s += '.' + el.classList[0];
    return s;
  }
  function visible(el) {
    const st = getComputedStyle(el);
    if (st.display === 'none' || st.visibility === 'hidden') return false;
    if (parseFloat(st.opacity) === 0) return false;
    const r = el.getBoundingClientRect();
    return r.width > 1 && r.height > 1;
  }
  const interactiveTags = ['A', 'BUTTON', 'INPUT', 'SELECT', 'TEXTAREA'];
  const boxes = [];
  document.querySelectorAll('a, button, input, select, textarea, img')
    .forEach(el => {
      if (!visible(el)) return;
      const r = el.getBoundingClientRect();
      boxes.push({
        selector: sel(el),
        interactive: interactiveTags.includes(el.tagName),
        text: (el.innerText || el.value || '').trim().slice(0, 40),
        x: Math.round(r.left + window.scrollX),
        y: Math.round(r.top + window.scrollY),
        width: Math.round(r.width),
        height: Math.round(r.height)
      });
    });
  return boxes;
}
"""


CONTRAST_JS = r"""
() => {
  function parseRgb(str) {
    const m = str && str.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)(?:,\s*([\d.]+))?\)/);
    if (!m) return null;
    return { r: +m[1], g: +m[2], b: +m[3], a: m[4] !== undefined ? +m[4] : 1 };
  }
  function lum(c) {
    const f = v => {
      v /= 255;
      return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
    };
    return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b);
  }
  function ratio(fg, bg) {
    const l1 = lum(fg), l2 = lum(bg);
    return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
  }
  function effectiveBg(el) {
    let cur = el;
    while (cur) {
      const bg = parseRgb(getComputedStyle(cur).backgroundColor);
      if (bg && bg.a > 0.1) return bg;
      cur = cur.parentElement;
    }
    return { r: 255, g: 255, b: 255, a: 1 };
  }
  function sel(el) {
    if (el.id) return '#' + CSS.escape(el.id);
    let s = el.tagName.toLowerCase();
    if (el.classList.length) s += '.' + el.classList[0];
    return s;
  }

  const lowContrast = [];
  const els = document.querySelectorAll('p, a, button, span, h1, h2, h3, h4, label, li');
  for (const el of els) {
    if (lowContrast.length >= 10) break;
    const text = (el.innerText || '').trim();
    if (!text) continue;
    const st = getComputedStyle(el);
    if (st.display === 'none' || st.visibility === 'hidden' || parseFloat(st.opacity) === 0) continue;
    const r = el.getBoundingClientRect();
    if (r.width <= 0 || r.height <= 0) continue;
    const fg = parseRgb(st.color);
    const bg = effectiveBg(el);
    if (!fg || fg.a === 0) continue;
    const cr = ratio(fg, bg);
    if (cr < 4.5) {
      lowContrast.push({
        selector: sel(el),
        text: text.slice(0, 40),
        contrast_ratio: Math.round(cr * 100) / 100,
        color: st.color,
        background: `rgb(${bg.r}, ${bg.g}, ${bg.b})`
      });
    }
  }
  return lowContrast;
}
"""