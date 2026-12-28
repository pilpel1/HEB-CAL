// פאנל יום: בטלפון מתחת ללוח, מ-992px עמודה בצד שמאל (סוף ה-RTL).
// בין 481 ל-991 אין פאנל.
// בדסקטופ ידית גרירה על התפר משנה את רוחב העמודה. לחיצה סוגרת/פותחת.
// Home/End וחיצים הם מקלדת בלבד כשהידית בפוקוס. המצב נשמר במכשיר.
// בחירת יום לא פותחת פאנל שכווץ.

let agendaAnimToken = 0;

function isCompactCalendar() {
    return window.matchMedia('(max-width: 480px)').matches;
}

function isDesktopAgenda() {
    return window.matchMedia('(min-width: 992px)').matches;
}

function showsDayAgenda() {
    return isCompactCalendar() || isDesktopAgenda();
}

/** זום דפדפן (פינץ'), לא זום של האפליקציה. מעל 1 — גרירה אחת מפנה את העמוד. */
function isPageZoomed() {
    const vv = window.visualViewport;
    if (!vv || !Number.isFinite(vv.scale)) {
        return false;
    }
    return vv.scale > 1.01;
}

function pinZoomScroll(top) {
    const stream = infiniteCalendar && infiniteCalendar.stream;
    if (!stream || top == null || stream.scrollTop === top) {
        return;
    }
    stream.scrollTop = top;
}

function syncPageZoomState() {
    const zoomed = isPageZoomed();
    const root = document.documentElement;
    const was = root.classList.contains('is-page-zoomed');
    const stream = infiniteCalendar && infiniteCalendar.stream;
    if (!zoomed && stream && infiniteCalendar.zoomScrollTop == null) {
        infiniteCalendar.restingScrollTop = stream.scrollTop;
    }
    if (was === zoomed) {
        if (zoomed) {
            pinZoomScroll(infiniteCalendar && infiniteCalendar.zoomScrollTop);
        }
        return;
    }
    // ברגע שה-scale עולה, scrollTop כבר זז (~רוחב פס הגלילה). מחזירים את הערך
    // שנשמר לפני הפינץ', לא את הערך שכבר סטה.
    const top = (infiniteCalendar && infiniteCalendar.restingScrollTop != null)
        ? infiniteCalendar.restingScrollTop
        : (stream ? stream.scrollTop : null);
    root.classList.toggle('is-page-zoomed', zoomed);
    if (!stream || top == null) {
        return;
    }
    pinZoomScroll(top);
    infiniteCalendar.zoomScrollTop = zoomed ? top : null;
    if (zoomed) {
        requestAnimationFrame(() => pinZoomScroll(infiniteCalendar.zoomScrollTop));
    }
}

function densityDivisor() {
    try {
        return localStorage.getItem('heb-cal-density') === 'compact' ? 9 : 6;
    } catch (error) {
        return 6;
    }
}

function isCompactDensity() {
    return densityDivisor() === 9;
}

function updateDensityToggle() {
    const compact = densityDivisor() === 9;
    document.querySelectorAll('[data-density-switch]').forEach((input) => {
        input.checked = compact;
    });
}

function clampAgendaShare(value) {
    return Math.min(1, Math.max(0, value));
}

function isCollapsedShare(share) {
    return share <= 0.001 || share >= 0.999;
}

function readStoredShare() {
    try {
        const raw = localStorage.getItem('heb-cal-agenda-split');
        const value = Number(raw);
        if (raw === null || !Number.isFinite(value)) {
            return 0.2;
        }
        return clampAgendaShare(value);
    } catch (error) {
        return 0.2;
    }
}

function readStoredPrev() {
    try {
        const value = Number(localStorage.getItem('heb-cal-agenda-split-prev'));
        if (!Number.isFinite(value) || isCollapsedShare(value)) {
            return 0.2;
        }
        return clampAgendaShare(value);
    } catch (error) {
        return 0.2;
    }
}

function writeAgendaShare(share) {
    try {
        localStorage.setItem('heb-cal-agenda-split', String(share));
    } catch (error) {
        /* מצב פרטי */
    }
}

function writeAgendaPrev(share) {
    if (isCollapsedShare(share)) {
        return;
    }
    try {
        localStorage.setItem('heb-cal-agenda-split-prev', String(share));
    } catch (error) {
        /* מצב פרטי */
    }
}

/** פיקסלים לפאנל. בלי גרירה חיה הפאנל הפתוח לא יורד מ-100px. */
function agendaPixels(track, share, live) {
    const clamped = clampAgendaShare(share);
    let agendaPx = Math.round(track.available * clamped);
    if (!live && clamped > 0.001 && clamped < 0.999) {
        agendaPx = Math.min(track.available, Math.max(100, agendaPx));
    }
    return Math.max(0, Math.min(track.available, agendaPx));
}

/** נעילה רכה רק בקצוות (סגור / מלא). באמצע נשמר הגובה המדויק. */
function snapAgendaShare(share) {
    const clamped = clampAgendaShare(share);
    const latch = 0.025;
    if (clamped <= latch) {
        return 0;
    }
    if (clamped >= 1 - latch) {
        return 1;
    }
    return clamped;
}

function activeAgendaShare() {
    const cal = document.querySelector('.calendar-container.infinite-calendar');
    const raw = cal && cal.dataset.agendaShare;
    const value = Number(raw);
    if (raw !== undefined && raw !== '' && Number.isFinite(value)) {
        return clampAgendaShare(value);
    }
    return readStoredShare();
}

function splitTrack() {
    const cal = document.querySelector('.calendar-container.infinite-calendar');
    const toolbar = cal && cal.querySelector('.calendar-toolbar');
    const handle = document.getElementById('agenda-resize');
    if (!cal || !toolbar || !handle) {
        return null;
    }
    const style = getComputedStyle(cal);
    const padTop = parseFloat(style.paddingTop) || 0;
    const padBottom = parseFloat(style.paddingBottom) || 0;
    const inner = cal.clientHeight - padTop - padBottom;
    const handleH = handle.offsetHeight || 28;
    const available = Math.max(0, inner - toolbar.offsetHeight - handleH);
    const contentTop = cal.getBoundingClientRect().top + padTop + toolbar.offsetHeight;
    return { available, handleH, contentTop };
}

function shareFromClientY(clientY) {
    const track = splitTrack();
    if (!track || track.available <= 0) {
        return 0.2;
    }
    const handleTop = clientY - track.handleH / 2;
    const agenda = track.contentTop + track.handleH + track.available - (handleTop + track.handleH);
    return clampAgendaShare(agenda / track.available);
}

function updateAgendaResizeUi(share) {
    const handle = document.getElementById('agenda-resize');
    const restore = document.getElementById('agenda-resize-restore');
    const agenda = document.getElementById('day-agenda');
    const stream = document.querySelector('.calendar-stream-frame');
    if (!handle) {
        return;
    }
    const collapsedAgenda = share <= 0.001;
    const collapsedGrid = share >= 0.999;
    const percent = Math.round(share * 100);
    handle.classList.toggle('is-collapsed', collapsedAgenda || collapsedGrid);
    handle.classList.toggle('is-collapsed-agenda', collapsedAgenda);
    handle.classList.toggle('is-collapsed-grid', collapsedGrid);
    handle.setAttribute('aria-valuenow', String(percent));
    handle.setAttribute('aria-valuetext', collapsedAgenda
        ? 'הפאנל סגור'
        : collapsedGrid
            ? 'הלוח סגור'
            : `${percent} אחוז לפאנל`);
    if (restore) {
        const label = collapsedAgenda ? 'הצג אירועים' : 'הצג לוח';
        restore.setAttribute('aria-label', label);
        restore.setAttribute('aria-hidden', collapsedAgenda || collapsedGrid ? 'false' : 'true');
        restore.tabIndex = collapsedAgenda || collapsedGrid ? 0 : -1;
    }
    // הסגירה האנכית היא רק של הטלפון. בדסקטופ הסגירה היא העמודה, ואסור שהמצב
    // השמור מהטלפון יסתיר אותה או יימחק כשהחלון מתרחב.
    if (isCompactCalendar()) {
        if (agenda) {
            agenda.toggleAttribute('inert', collapsedAgenda);
            agenda.setAttribute('aria-hidden', collapsedAgenda ? 'true' : 'false');
        }
        if (stream) {
            stream.toggleAttribute('inert', collapsedGrid);
        }
    } else if (stream) {
        stream.removeAttribute('inert');
    }
}

function readAgendaCollapsed() {
    try {
        return localStorage.getItem('heb-cal-agenda-collapsed') === '1';
    } catch (error) {
        return false;
    }
}

function writeAgendaCollapsed(collapsed) {
    try {
        localStorage.setItem('heb-cal-agenda-collapsed', collapsed ? '1' : '0');
    } catch (error) {
        /* מצב פרטי */
    }
}

function desktopPanelInner(cal) {
    const style = getComputedStyle(cal);
    const pad = (parseFloat(style.paddingLeft) || 0) + (parseFloat(style.paddingRight) || 0);
    return Math.max(0, cal.clientWidth - pad);
}

/** רוחב העמודה לפי הסמן: התפר עוקב אחרי clientX, כמו גובה הטלפון אחרי clientY. */
function desktopPxFromClientX(clientX) {
    const cal = document.querySelector('.calendar-container.infinite-calendar');
    if (!cal) {
        return 0;
    }
    const padLeft = parseFloat(getComputedStyle(cal).paddingLeft) || 0;
    return clientX - (cal.getBoundingClientRect().left + padLeft);
}

function isDesktopAgendaResizing() {
    const cal = document.querySelector('.calendar-container.infinite-calendar');
    return Boolean(cal && cal.classList.contains('is-agenda-resizing'));
}

function desktopPanelMaxPx(inner) {
    return Math.round(Math.max(280, inner * 0.55));
}

function desktopDefaultPx(inner) {
    return Math.round(Math.min(380, Math.max(280, inner * 0.25)));
}

function clampDesktopPanelPx(px, inner) {
    if (inner <= 0) {
        return 0;
    }
    return Math.max(0, Math.min(desktopPanelMaxPx(inner), Math.round(px)));
}

function snapDesktopPanelPx(px, inner) {
    const clamped = clampDesktopPanelPx(px, inner);
    if (clamped <= 40) {
        return 0;
    }
    return clamped;
}

function readDesktopPanelShare() {
    try {
        const raw = localStorage.getItem('heb-cal-agenda-panel-share');
        const value = Number(raw);
        if (raw === null || raw === '' || !Number.isFinite(value)) {
            return null;
        }
        return Math.min(1, Math.max(0, value));
    } catch (error) {
        return null;
    }
}

function writeDesktopPanelShare(share) {
    try {
        localStorage.setItem('heb-cal-agenda-panel-share', String(share));
    } catch (error) {
        /* מצב פרטי */
    }
}

function desktopShareFromPx(px, inner) {
    if (inner <= 0) {
        return 0;
    }
    return Math.min(1, Math.max(0, px / inner));
}

/** רוחב העמודה הפתוחה: שמור במכשיר, או clamp(280px, 25%, 380px). */
function agendaOpenPx(cal) {
    const inner = desktopPanelInner(cal);
    const stored = readDesktopPanelShare();
    if (stored != null && stored > 0.001) {
        const px = snapDesktopPanelPx(inner * stored, inner);
        if (px > 0) {
            return px;
        }
    }
    return desktopDefaultPx(inner);
}

function applyDesktopAgendaWidth(px, options) {
    const cal = document.querySelector('.calendar-container.infinite-calendar');
    if (!cal || !isDesktopAgenda()) {
        return;
    }
    const live = Boolean(options && options.live);
    const inner = desktopPanelInner(cal);
    const next = live ? clampDesktopPanelPx(px, inner) : snapDesktopPanelPx(px, inner);
    const collapsed = next <= 0;
    cal.classList.toggle('is-agenda-resizing', live);
    if (collapsed) {
        agendaAnimToken += 1;
        cal.style.removeProperty('--agenda-panel');
        cal.classList.add('is-agenda-collapsed');
        syncAgendaCollapsedChrome(true);
        return;
    }
    cal.classList.remove('is-agenda-collapsed');
    cal.style.setProperty('--agenda-panel', `${next}px`);
    syncAgendaCollapsedChrome(false);
}

function setDesktopAgendaWidth(px) {
    const cal = document.querySelector('.calendar-container.infinite-calendar');
    if (!cal || !isDesktopAgenda()) {
        return;
    }
    const inner = desktopPanelInner(cal);
    const next = snapDesktopPanelPx(px, inner);
    if (next <= 0) {
        writeAgendaCollapsed(true);
        applyDesktopAgendaWidth(0);
        settleAgendaLayout();
        return;
    }
    writeAgendaCollapsed(false);
    writeDesktopPanelShare(desktopShareFromPx(next, inner));
    applyDesktopAgendaWidth(next);
    settleAgendaLayout();
}

function readAgendaPanelPx(cal) {
    const inline = cal.style.getPropertyValue('--agenda-panel').trim();
    if (inline) {
        const value = parseFloat(inline);
        if (Number.isFinite(value)) {
            return value;
        }
    }
    const agenda = document.getElementById('day-agenda');
    return agenda ? agenda.getBoundingClientRect().width : 0;
}

function settleAgendaLayout() {
    const run = () => {
        if (typeof syncWeekRowHeight === 'function') {
            syncWeekRowHeight();
        }
        if (typeof scheduleMaintain === 'function') {
            scheduleMaintain();
        }
    };
    if (typeof preserveScrollAnchor === 'function'
        && typeof infiniteCalendar !== 'undefined'
        && infiniteCalendar.ready
        && infiniteCalendar.stream
        && infiniteCalendar.body) {
        preserveScrollAnchor(run);
        return;
    }
    run();
}

function animateAgendaPanel(cal, toPx, done) {
    const token = ++agendaAnimToken;
    const fromPx = readAgendaPanelPx(cal);
    if (Math.abs(fromPx - toPx) < 0.5) {
        if (toPx <= 0.5 || readDesktopPanelShare() == null) {
            cal.style.removeProperty('--agenda-panel');
        } else {
            cal.style.setProperty('--agenda-panel', `${Math.round(toPx)}px`);
        }
        if (done) {
            done();
        }
        return;
    }
    const started = performance.now();
    const duration = 180;
    cal.style.setProperty('--agenda-panel', `${fromPx}px`);
    const step = (now) => {
        if (token !== agendaAnimToken) {
            return;
        }
        const t = Math.min(1, (now - started) / duration);
        const eased = 1 - Math.pow(1 - t, 3);
        const width = fromPx + (toPx - fromPx) * eased;
        cal.style.setProperty('--agenda-panel', `${width.toFixed(1)}px`);
        if (t < 1) {
            requestAnimationFrame(step);
            return;
        }
        if (toPx <= 0.5 || readDesktopPanelShare() == null) {
            cal.style.removeProperty('--agenda-panel');
        } else {
            cal.style.setProperty('--agenda-panel', `${Math.round(toPx)}px`);
        }
        if (done) {
            done();
        }
    };
    requestAnimationFrame(step);
}

function syncAgendaCollapsedChrome(on) {
    const toggle = document.getElementById('day-agenda-toggle');
    const agenda = document.getElementById('day-agenda');
    if (toggle) {
        toggle.setAttribute('aria-expanded', on ? 'false' : 'true');
        toggle.setAttribute(
            'aria-label',
            on ? 'גרור או לחץ להצגת אירועי היום' : 'גרור לשינוי רוחב אירועי היום'
        );
    }
    if (!agenda) {
        return;
    }
    if (on && agenda.contains(document.activeElement) && toggle) {
        toggle.focus();
    }
    agenda.toggleAttribute('inert', on);
    if (on) {
        agenda.setAttribute('aria-hidden', 'true');
    } else {
        agenda.removeAttribute('aria-hidden');
    }
}

/**
 * collapsed הוא מה שנשמר במכשיר. העמודה נסגרת רק מ-992px.
 * animate רק בלחיצה — לא בטעינה ולא כשרוחב החלון משתנה.
 */
function applyAgendaCollapsed(collapsed, options) {
    const cal = document.querySelector('.calendar-container.infinite-calendar');
    if (!cal) {
        return;
    }
    const wantAnim = Boolean(options && options.animate);
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const on = Boolean(collapsed) && isDesktopAgenda();
    syncAgendaCollapsedChrome(on);
    if (!wantAnim || !isDesktopAgenda() || reduce) {
        agendaAnimToken += 1;
        cal.classList.toggle('is-agenda-collapsed', on);
        if (on || readDesktopPanelShare() == null) {
            cal.style.removeProperty('--agenda-panel');
        } else {
            cal.style.setProperty('--agenda-panel', `${agendaOpenPx(cal)}px`);
        }
        if (wantAnim) {
            settleAgendaLayout();
        }
        return;
    }
    if (on) {
        const from = readAgendaPanelPx(cal);
        cal.style.setProperty('--agenda-panel', `${from}px`);
        cal.classList.add('is-agenda-collapsed');
        animateAgendaPanel(cal, 0, settleAgendaLayout);
        return;
    }
    const to = agendaOpenPx(cal);
    cal.style.setProperty('--agenda-panel', `${readAgendaPanelPx(cal)}px`);
    cal.classList.remove('is-agenda-collapsed');
    animateAgendaPanel(cal, to, settleAgendaLayout);
}

function setAgendaCollapsed(collapsed) {
    writeAgendaCollapsed(collapsed);
    applyAgendaCollapsed(collapsed, { animate: true });
}

function bindAgendaToggle() {
    const toggle = document.getElementById('day-agenda-toggle');
    if (!toggle || toggle.dataset.bound === '1') {
        return;
    }
    toggle.dataset.bound = '1';
    let drag = null;

    // הידית יושבת על התפר ומכסה ~9px מהלוח. בלי preventDefault כרום מגלגל
    // את #calendar-stream מתחת לסמן (גלגלת/פד), גם כש-elementFromPoint הוא הידית.
    const eatScroll = (event) => {
        event.preventDefault();
        event.stopPropagation();
    };
    toggle.addEventListener('wheel', eatScroll, { passive: false, capture: true });

    toggle.addEventListener('click', (event) => {
        if (!isDesktopAgenda()) {
            return;
        }
        if (toggle.dataset.suppressClick === '1') {
            delete toggle.dataset.suppressClick;
            event.preventDefault();
            return;
        }
        setAgendaCollapsed(!readAgendaCollapsed());
    });

    const pinStreamScroll = () => {
        if (!drag || !drag.stream || drag.pinned == null) {
            return;
        }
        if (drag.stream.scrollTop !== drag.pinned) {
            drag.stream.scrollTop = drag.pinned;
        }
    };
    const eatStreamScroll = (event) => {
        event.preventDefault();
        event.stopPropagation();
        pinStreamScroll();
    };
    const lockStream = (stream) => {
        if (!stream) {
            return;
        }
        stream.addEventListener('scroll', pinStreamScroll, { capture: true });
        stream.addEventListener('wheel', eatStreamScroll, { passive: false, capture: true });
    };
    const unlockStream = (stream) => {
        if (!stream) {
            return;
        }
        stream.removeEventListener('scroll', pinStreamScroll, { capture: true });
        stream.removeEventListener('wheel', eatStreamScroll, { capture: true });
    };

    toggle.addEventListener('pointerdown', (event) => {
        if (!isDesktopAgenda()) {
            return;
        }
        if (event.button !== undefined && event.button !== 0) {
            return;
        }
        if (isPageZoomed()) {
            return;
        }
        const cal = document.querySelector('.calendar-container.infinite-calendar');
        if (!cal) {
            return;
        }
        // בלי זה גרירת בחירת טקסט מעל הלוח מגלגלת אותו (autoscroll).
        event.preventDefault();
        event.stopPropagation();
        toggle.focus({ preventScroll: true });
        toggle.setPointerCapture(event.pointerId);
        const stream = (typeof infiniteCalendar !== 'undefined' && infiniteCalendar.stream)
            ? infiniteCalendar.stream
            : document.getElementById('calendar-stream');
        cal.classList.add('is-agenda-resizing');
        drag = {
            id: event.pointerId,
            x: event.clientX,
            y: event.clientY,
            moved: false,
            stream,
            pinned: stream ? stream.scrollTop : null,
        };
        lockStream(stream);
        pinStreamScroll();
    });

    toggle.addEventListener('pointermove', (event) => {
        if (!drag || event.pointerId !== drag.id || !isDesktopAgenda()) {
            return;
        }
        event.preventDefault();
        event.stopPropagation();
        pinStreamScroll();
        // כמו בטלפון: אחרי סף קטן התפר עוקב אחרי הסמן (כאן רוחב / clientX).
        if (!drag.moved
            && Math.abs(event.clientX - drag.x) < 6
            && Math.abs(event.clientY - drag.y) < 6) {
            return;
        }
        drag.moved = true;
        agendaAnimToken += 1;
        applyDesktopAgendaWidth(desktopPxFromClientX(event.clientX), { live: true });
        pinStreamScroll();
    });

    const finishDrag = (event) => {
        if (!drag || event.pointerId !== drag.id) {
            return;
        }
        const info = drag;
        drag = null;
        unlockStream(info.stream);
        if (info.stream && info.pinned != null) {
            info.stream.scrollTop = info.pinned;
        }
        const cal = document.querySelector('.calendar-container.infinite-calendar');
        if (cal) {
            cal.classList.remove('is-agenda-resizing');
        }
        if (!info.moved) {
            return;
        }
        toggle.dataset.suppressClick = '1';
        if (!cal || !isDesktopAgenda()) {
            return;
        }
        setDesktopAgendaWidth(desktopPxFromClientX(event.clientX));
    };
    toggle.addEventListener('pointerup', finishDrag);
    toggle.addEventListener('pointercancel', finishDrag);

    toggle.addEventListener('keydown', (event) => {
        if (!isDesktopAgenda()) {
            return;
        }
        const cal = document.querySelector('.calendar-container.infinite-calendar');
        if (!cal) {
            return;
        }
        const inner = desktopPanelInner(cal);
        const current = readAgendaCollapsed() ? 0 : readAgendaPanelPx(cal);
        const step = Math.max(24, Math.round(inner * 0.05));
        let next = current;
        if (event.key === 'ArrowRight' || event.key === 'ArrowUp') {
            next = current + step;
        } else if (event.key === 'ArrowLeft' || event.key === 'ArrowDown') {
            next = current - step;
        } else if (event.key === 'Home') {
            next = 0;
        } else if (event.key === 'End') {
            next = desktopPanelMaxPx(inner);
        } else {
            return;
        }
        event.preventDefault();
        setDesktopAgendaWidth(next);
    });
}

/** share הוא החלק של הפאנל מתוך השטח שמתחת לסרגל (0 סגור, 1 הלוח סגור). */
function applyAgendaSplit(share, options) {
    const cal = document.querySelector('.calendar-container.infinite-calendar');
    if (!cal) {
        return;
    }
    const next = clampAgendaShare(share);
    cal.dataset.agendaShare = String(next);
    updateAgendaResizeUi(next);
    const handle = document.getElementById('agenda-resize');
    const live = (options && options.live) || (handle && handle.dataset.agendaDragging === '1');
    if (!isCompactCalendar()) {
        if (cal.style.gridTemplateRows) {
            cal.style.removeProperty('grid-template-rows');
        }
        return;
    }
    const track = splitTrack();
    if (!track) {
        return;
    }
    const agendaPx = agendaPixels(track, next, live);
    const streamPx = Math.max(0, track.available - agendaPx);
    const rows = `auto ${streamPx}px auto ${agendaPx}px`;
    if (cal.style.gridTemplateRows !== rows) {
        cal.style.gridTemplateRows = rows;
        // חלון הרשת השתנה — למלא שבועות מעבר לקצה, בלי לגעת בגובה התא
        if (typeof scheduleMaintain === 'function') {
            scheduleMaintain();
        }
    }
}

function restoreAgendaSplit() {
    const prev = snapAgendaShare(readStoredPrev());
    applyAgendaSplit(prev);
    writeAgendaShare(prev);
    document.getElementById('agenda-resize')?.focus();
}

function bindAgendaResize() {
    const handle = document.getElementById('agenda-resize');
    if (!handle || handle.dataset.bound === '1') {
        return;
    }
    handle.dataset.bound = '1';
    let drag = null;

    handle.addEventListener('pointerdown', (event) => {
        if (event.button !== undefined && event.button !== 0) {
            return;
        }
        if (isPageZoomed()) {
            return;
        }
        handle.setPointerCapture(event.pointerId);
        handle.dataset.agendaDragging = '1';
        drag = {
            id: event.pointerId,
            y: event.clientY,
            start: activeAgendaShare(),
            moved: false,
        };
    });

    handle.addEventListener('pointermove', (event) => {
        if (!drag || event.pointerId !== drag.id) {
            return;
        }
        if (Math.abs(event.clientY - drag.y) < 6) {
            return;
        }
        drag.moved = true;
        // הידית משנה רק את גובה חלון הרשת. גובה התא נשאר לפי הצפיפות.
        applyAgendaSplit(shareFromClientY(event.clientY), { live: true });
    });

    const finishDrag = (event) => {
        if (!drag || event.pointerId !== drag.id) {
            return;
        }
        const info = drag;
        drag = null;
        delete handle.dataset.agendaDragging;
        if (!info.moved) {
            // אחרי setPointerCapture היעד הוא הידית, לא הכפתור. הקשה בלי תזוזה על מצב סגור משחזרת
            if (isCollapsedShare(info.start)) {
                restoreAgendaSplit();
            }
            return;
        }
        handle.dataset.suppressClick = '1';
        const snapped = snapAgendaShare(shareFromClientY(event.clientY));
        if (isCollapsedShare(snapped) && !isCollapsedShare(info.start)) {
            writeAgendaPrev(snapAgendaShare(info.start));
        }
        if (!isCollapsedShare(snapped)) {
            writeAgendaPrev(snapped);
        }
        applyAgendaSplit(snapped);
        writeAgendaShare(snapped);
    };
    handle.addEventListener('pointerup', finishDrag);
    handle.addEventListener('pointercancel', finishDrag);

    handle.addEventListener('keydown', (event) => {
        const current = snapAgendaShare(activeAgendaShare());
        let next = current;
        if (event.key === 'ArrowUp') {
            next = snapAgendaShare(current + 0.05);
        } else if (event.key === 'ArrowDown') {
            next = snapAgendaShare(current - 0.05);
        } else if (event.key === 'Home') {
            next = 0;
        } else if (event.key === 'End') {
            next = 1;
        } else {
            return;
        }
        event.preventDefault();
        if (next === current) {
            return;
        }
        if (isCollapsedShare(next)) {
            writeAgendaPrev(current);
        } else {
            writeAgendaPrev(next);
        }
        applyAgendaSplit(next);
        writeAgendaShare(next);
    });

    document.getElementById('agenda-resize-restore')?.addEventListener('click', (event) => {
        if (handle.dataset.suppressClick === '1') {
            delete handle.dataset.suppressClick;
            event.preventDefault();
            return;
        }
        event.preventDefault();
        restoreAgendaSplit();
    });
}

/** הכרטיס ממלא בדיוק את הגובה הנראה (כולל סרגל הכתובת באנדרואיד). */
function syncCalendarFrame() {
    const cal = document.querySelector('.calendar-container.infinite-calendar');
    if (!cal) {
        return;
    }
    syncPageZoomState();
    // בזום לא מצמצמים לגובה ה-visualViewport — זה מבטל את הפאן של הדפדפן
    if (isPageZoomed()) {
        return;
    }
    if (!isCompactCalendar()) {
        cal.style.removeProperty('height');
        if (cal.style.gridTemplateRows) {
            cal.style.removeProperty('grid-template-rows');
        }
        if (isDesktopAgenda()) {
            // ResizeObserver על הלוח רץ כשהעמודה משתנה. בלי זה הוא מוחק
            // את --agenda-panel החי ומחזיר את הרוחב השמור / ברירת המחדל.
            if (!isDesktopAgendaResizing()) {
                if (readAgendaCollapsed()) {
                    applyDesktopAgendaWidth(0);
                } else {
                    const stored = readDesktopPanelShare();
                    if (stored == null) {
                        cal.style.removeProperty('--agenda-panel');
                        cal.classList.remove('is-agenda-collapsed');
                        syncAgendaCollapsedChrome(false);
                    } else {
                        applyDesktopAgendaWidth(desktopPanelInner(cal) * stored);
                    }
                }
            }
        } else {
            applyAgendaSplit(activeAgendaShare());
        }
        return;
    }
    const vv = window.visualViewport;
    const viewportH = Math.round(vv ? vv.height : window.innerHeight);
    const top = cal.getBoundingClientRect().top - (vv ? vv.offsetTop : 0);
    const available = Math.max(320, viewportH - Math.max(0, Math.round(top)) - 2);
    const next = `${available}px`;
    if (cal.style.height !== next) {
        cal.style.height = next;
    }
    applyAgendaSplit(activeAgendaShare());
}

/**
 * גובה הסרגל כששורת הפעולות סגורה: כותרת החודש ופס החץ בלבד.
 * זה הסרגל הנמוך, ולכן יוצא ממנו גובה התא הגדול יותר.
 */
function collapsedToolbarHeight(toolbar) {
    if (toolbar.classList.contains('is-collapsed')) {
        return toolbar.offsetHeight;
    }
    const month = toolbar.querySelector('.toolbar-month-label');
    const collapse = document.getElementById('header-collapse');
    const style = getComputedStyle(toolbar);
    const pad = (parseFloat(style.paddingTop) || 0) + (parseFloat(style.paddingBottom) || 0);
    const gap = parseFloat(style.rowGap || style.gap) || 0;
    const monthH = month ? month.offsetHeight : 0;
    const collapseShown = collapse && getComputedStyle(collapse).display !== 'none';
    const collapseH = collapseShown ? (collapse.offsetHeight || 28) : 0;
    const between = monthH > 0 && collapseH > 0 ? gap : 0;
    return monthH + collapseH + pad + between;
}

/**
 * גובה אזור השורות כאילו החלוקה היא 80/20 והסרגל העליון סגור.
 * לא תלוי בידית ולא בפתיחת שורת הפעולות: שתיהן רק חושפות או מסתירות שורות.
 */
function referenceWeekRowsArea() {
    const stream = infiniteCalendar.stream;
    const header = stream && stream.querySelector('.weekday-header');
    const headerH = header ? header.offsetHeight : 0;
    const cal = document.querySelector('.calendar-container.infinite-calendar');
    const toolbar = cal && cal.querySelector('.calendar-toolbar');
    const handle = document.getElementById('agenda-resize');
    if (cal && toolbar && handle) {
        const style = getComputedStyle(cal);
        const padTop = parseFloat(style.paddingTop) || 0;
        const padBottom = parseFloat(style.paddingBottom) || 0;
        const inner = cal.clientHeight - padTop - padBottom;
        const handleH = handle.offsetHeight || 28;
        const chrome = Math.min(toolbar.offsetHeight, collapsedToolbarHeight(toolbar));
        const available = Math.max(0, inner - chrome - handleH);
        const streamPx = available - agendaPixels({ available, handleH }, 0.2, false);
        return streamPx - headerH;
    }
    if (!stream) {
        return 0;
    }
    return stream.clientHeight - headerH;
}

/** בטלפון גובה שורה = רשת 80/20 של הסרגל הסגור / 6 (או / 9 במצב צפוף). */
function syncWeekRowHeight() {
    const root = document.documentElement;
    const stream = infiniteCalendar.stream;
    // הצפיפות חלה גם בדסקטופ (CSS). גובה השורה הקבוע נשאר רק בטלפון.
    root.dataset.calDensity = densityDivisor() === 9 ? 'compact' : 'comfortable';
    // בזום לא מחשבים מחדש גובה שורה: זה מזיז את scrollTop באמצע פאן.
    if (isPageZoomed()) {
        return;
    }
    if (!isCompactCalendar() || !stream) {
        if (root.style.getPropertyValue('--week-row-height')) {
            root.style.removeProperty('--week-row-height');
        }
        if (typeof fitRenderedWeekChips === 'function') {
            fitRenderedWeekChips();
        }
        return;
    }
    const grid = referenceWeekRowsArea();
    if (grid < 80) {
        return;
    }
    const divisor = densityDivisor();
    const next = `${Math.max(28, Math.floor(grid / divisor))}px`;
    const width = stream.clientWidth;
    if (root.style.getPropertyValue('--week-row-height') === next) {
        // הרוחב משנה שבירת שורה בלי לשנות את גובה הצפיפות
        if (infiniteCalendar.chipFitWidth !== width
            && infiniteCalendar.ready
            && infiniteCalendar.body
            && infiniteCalendar.body.rows.length
            && typeof fitRenderedWeekChips === 'function') {
            preserveScrollAnchor(() => fitRenderedWeekChips());
        }
        return;
    }
    const apply = () => {
        root.style.setProperty('--week-row-height', next);
        if (typeof fitRenderedWeekChips === 'function') {
            fitRenderedWeekChips();
        }
    };
    if (infiniteCalendar.ready && infiniteCalendar.body && infiniteCalendar.body.rows.length) {
        preserveScrollAnchor(apply);
    } else {
        apply();
    }
}

function setCalendarDensity(mode) {
    const next = mode === 'compact' ? 'compact' : 'comfortable';
    const already = (densityDivisor() === 9) === (next === 'compact');
    if (!already) {
        try {
            localStorage.setItem('heb-cal-density', next);
        } catch (error) {
            /* מצב פרטי — נשאר עד רענון */
        }
    }
    updateDensityToggle();
    if (already) {
        return;
    }
    syncCalendarFrame();
    syncWeekRowHeight();
    if (typeof updateVisibleMonthLabel === 'function') {
        updateVisibleMonthLabel();
    }
}

function readHeaderCollapsed() {
    try {
        return localStorage.getItem('heb-cal-header-collapsed') === '1';
    } catch (error) {
        return false;
    }
}

function applyHeaderCollapsed(collapsed) {
    const toolbar = document.getElementById('calendar-toolbar');
    if (!toolbar) {
        return;
    }
    const hide = Boolean(collapsed) && isCompactCalendar();
    toolbar.classList.toggle('is-collapsed', Boolean(collapsed));
    const toggle = document.getElementById('header-collapse');
    if (toggle) {
        toggle.setAttribute('aria-expanded', hide ? 'false' : 'true');
        toggle.setAttribute('aria-label', hide ? 'הצג פעולות' : 'הסתר פעולות');
    }
    const actions = document.getElementById('toolbar-actions');
    if (actions) {
        actions.toggleAttribute('inert', hide);
    }
    if (hide) {
        const jump = document.getElementById('jumpToDateBtn');
        if (jump && window.bootstrap && bootstrap.Dropdown) {
            const menu = bootstrap.Dropdown.getInstance(jump);
            if (menu) {
                menu.hide();
            }
        }
    }
}

function setHeaderCollapsed(collapsed) {
    try {
        localStorage.setItem('heb-cal-header-collapsed', collapsed ? '1' : '0');
    } catch (error) {
        /* מצב פרטי — נשאר עד רענון */
    }
    applyHeaderCollapsed(collapsed);
    syncCalendarFrame();
    syncWeekRowHeight();
}

function initCalendarChrome() {
    const toolbar = document.getElementById('calendar-toolbar');
    if (!toolbar || toolbar.dataset.chromeBound === '1') {
        return;
    }
    toolbar.dataset.chromeBound = '1';
    applyHeaderCollapsed(readHeaderCollapsed());
    updateDensityToggle();

    document.getElementById('header-collapse')?.addEventListener('click', () => {
        setHeaderCollapsed(!readHeaderCollapsed());
    });
}

function initDensitySwitch() {
    const input = document.querySelector('[data-density-switch]');
    if (!input || input.dataset.bound === '1') {
        return;
    }
    input.dataset.bound = '1';
    updateDensityToggle();
    input.addEventListener('change', () => {
        setCalendarDensity(input.checked ? 'compact' : 'comfortable');
    });
}

document.addEventListener('DOMContentLoaded', () => {
    initCalendarChrome();
    initDensitySwitch();
});

function syncAgendaSelection() {
    document.querySelectorAll('#calendar-weeks td.is-agenda-day').forEach((td) => {
        td.classList.remove('is-agenda-day');
    });
    if (!showsDayAgenda() || !infiniteCalendar.agendaDate) {
        return;
    }
    const cell = document.querySelector(
        `#calendar-weeks td[data-date="${infiniteCalendar.agendaDate}"]`
    );
    if (cell) {
        cell.classList.add('is-agenda-day');
    }
}

function ensureAgendaDayVisible(dateStr) {
    const cell = document.querySelector(`#calendar-weeks td[data-date="${dateStr}"]`);
    const stream = infiniteCalendar.stream;
    if (!cell || !stream) {
        return;
    }
    const row = cell.parentElement;
    const top = contentTopY();
    const bottom = stream.getBoundingClientRect().bottom;
    const rect = row.getBoundingClientRect();
    if (rect.height < 1) {
        return;
    }
    const visible = Math.min(rect.bottom, bottom) - Math.max(rect.top, top);
    const need = Math.min(rect.height, bottom - top);
    if (visible >= need * 0.6) {
        return;
    }
    const delta = rect.top < top ? rect.top - top : rect.bottom - bottom;
    if (Math.abs(delta) > stream.clientHeight) {
        return;
    }
    stream.scrollTop += delta;
}

/** תיאור מלא מתחת לכותרת. ריק / רווחים בלבד - בלי תוספת. שורות וגלישה נשמרים. */
function agendaDescriptionHtml(event) {
    const text = String((event && event.description) || '')
        .replace(/\r\n/g, '\n')
        .replace(/\r/g, '\n')
        .trim();
    if (!text) {
        return '';
    }
    return ` <span class="agenda-desc">${escapeHtml(text)}</span>`;
}

function renderDayAgenda(dateStr) {
    const title = document.getElementById('day-agenda-title');
    const list = document.getElementById('day-agenda-list');
    if (!title || !list || !dateStr) {
        return;
    }

    const day = typeof dayInfoFor === 'function' ? dayInfoFor(dateStr) : null;
    const hebCore = day ? `${get_hebrew_day(day.hebrew_day)}׳ ${day.hebrew_month}` : '';
    let heb = hebCore;
    let greg = formatShortGregorian(dateStr);
    if (isDesktopAgenda()) {
        if (day && day.hebrew_year) {
            heb = hebCore ? `${hebCore} ${day.hebrew_year}` : String(day.hebrew_year);
        }
        const parts = String(dateStr).split('-');
        if (parts.length === 3) {
            const monthName = GREGORIAN_MONTH_NAMES_HE[Number(parts[1]) - 1] || '';
            greg = `${Number(parts[2])} ${monthName} ${parts[0]}`.trim();
        }
    }
    const hebEl = title.querySelector('.day-agenda-heb');
    const gregEl = title.querySelector('.day-agenda-greg');
    if (hebEl && gregEl) {
        hebEl.textContent = heb || '';
        gregEl.textContent = greg || '';
        title.classList.toggle('is-single', !heb || !greg);
    } else {
        title.textContent = [heb, greg].filter(Boolean).join(' · ');
    }

    const items = [];
    const jewish = (typeof monthEntryFor === 'function'
        ? monthEntryFor(dateStr)?.jewish[dateStr]
        : null) || [];
    const sortedJewish = [...jewish].sort((a, b) => {
        const order = { parasha: 1, holiday: 2, fast: 3 };
        return (order[a.type] || 9) - (order[b.type] || 9);
    });
    for (const ev of sortedJewish) {
        const kind = ['parasha', 'holiday', 'fast'].includes(ev.type) ? ev.type : 'holiday';
        items.push(
            `<li class="agenda-item agenda-${kind}"><span class="agenda-text">${escapeHtml(ev.name)}</span></li>`
        );
    }

    const events = (infiniteCalendar.eventsCache || [])
        .filter((ev) => isDateInRange(dateStr, ev.gregorian_date, ev.end_date))
        .sort(compareEventsByTime);
    for (const ev of events) {
        const clock = typeof formatEventTimeRange === 'function'
            ? formatEventTimeRange(ev)
            : (ev.time || '');
        const time = clock
            ? `<span class="agenda-time">${escapeHtml(clock)}</span>`
            : '';
        const range = ev.end_date && ev.end_date > ev.gregorian_date
            ? `<span class="agenda-range">עד ${escapeHtml(formatShortGregorian(ev.end_date))}</span>`
            : '';
        const swatchStyle = ev.color
            ? ` style="background: rgba(${getColorRGBA(ev.color)})"`
            : '';
        const fill = typeof eventChipFill === 'function' ? eventChipFill(ev) : '';
        const highlightStyle = fill ? ` style="background-color: ${fill}"` : '';
        const colored = fill ? ' is-colored' : '';
        const occurrence = escapeHtml(ev.occurrence_date || ev.gregorian_date || '');
        const recurring = ev.recurrence_freq ? '1' : '0';
        const icon = typeof repeatIconHtml === 'function' ? repeatIconHtml(ev) : '';
        const gcal = typeof isGoogleEvent === 'function' && isGoogleEvent(ev);
        const gcalHtml = gcal
            ? `${typeof googleBadgeHtml === 'function' ? googleBadgeHtml(ev) : ''}<span class="agenda-gcal-note">לעריכה ביומן גוגל</span>`
            : '';
        const descHtml = agendaDescriptionHtml(ev);
        const textClass = descHtml ? 'agenda-text has-desc' : 'agenda-text';
        items.push(
            `<li class="agenda-item agenda-event${colored}" data-event-id="${ev.id}" data-occurrence-date="${occurrence}" data-recurring="${recurring}">`
            + `<span class="agenda-swatch${ev.color ? '' : ' is-empty'}"${swatchStyle}></span>`
            + `<span class="agenda-highlight"${highlightStyle}>${time}`
            + `<span class="${textClass}">${gcalHtml}${icon}${escapeHtml(ev.title || '')}${descHtml}</span></span>${range}</li>`
        );
    }

    list.innerHTML = items.length
        ? items.join('')
        : '<li class="agenda-empty">אין אירועים</li>';
    syncAgendaSelection();
}

/** תאריך ברירת מחדל לאירוע חדש: היום הנבחר בלוח, ואם אין בחירה — היום. */
function defaultNewEventDate() {
    const selected = (typeof infiniteCalendar !== 'undefined' && infiniteCalendar.agendaDate) || '';
    if (selected) {
        return selected;
    }
    if (typeof getTodayDateStr === 'function') {
        return getTodayDateStr();
    }
    return typeof formatDate === 'function' ? formatDate(new Date()) : '';
}

function selectAgendaDay(dateStr, options) {
    if (!document.getElementById('day-agenda') || !dateStr) {
        return;
    }
    // היום הנבחר מתעדכן גם כשהעמודה סגורה. לא פותחים אותה מכאן.
    infiniteCalendar.agendaDate = dateStr;
    renderDayAgenda(dateStr);
    if (options && options.reveal) {
        ensureAgendaDayVisible(dateStr);
    }
}

function initDayAgenda() {
    const root = document.getElementById('day-agenda');
    if (!root || root.dataset.bound === '1') {
        return;
    }
    root.dataset.bound = '1';

    initCalendarChrome();
    bindAgendaResize();
    bindAgendaToggle();
    applyAgendaCollapsed(readAgendaCollapsed());
    syncPageZoomState();
    const onViewport = () => {
        syncPageZoomState();
        if (isPageZoomed()) {
            return;
        }
        applyHeaderCollapsed(readHeaderCollapsed());
        syncCalendarFrame();
        syncWeekRowHeight();
    };
    window.addEventListener('resize', onViewport);
    window.addEventListener('orientationchange', onViewport);
    if (window.visualViewport) {
        window.visualViewport.addEventListener('resize', onViewport);
        window.visualViewport.addEventListener('scroll', onViewport);
    }

    document.getElementById('day-agenda-add')?.addEventListener('click', () => {
        openQuickEventModal(defaultNewEventDate());
    });

    document.getElementById('day-agenda-list')?.addEventListener('click', (event) => {
        const item = event.target.closest('.agenda-event[data-event-id]');
        if (!item) {
            return;
        }
        openEditEventModal(
            item.getAttribute('data-event-id'),
            item.getAttribute('data-occurrence-date')
        );
    });

    const onChromeChange = () => {
        applyHeaderCollapsed(readHeaderCollapsed());
        applyAgendaCollapsed(readAgendaCollapsed());
        if (!infiniteCalendar.ready || !infiniteCalendar.body) {
            return;
        }
        syncCalendarFrame();
        syncWeekRowHeight();
        const events = infiniteCalendar.eventsCache || [];
        preserveScrollAnchor(() => {
            for (const row of infiniteCalendar.body.rows) {
                paintWeekRow(row, events);
            }
        });
        if (infiniteCalendar.agendaDate) {
            renderDayAgenda(infiniteCalendar.agendaDate);
        }
    };
    window.matchMedia('(max-width: 480px)').addEventListener('change', onChromeChange);
    window.matchMedia('(min-width: 992px)').addEventListener('change', onChromeChange);
}
