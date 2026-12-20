// ציור אירועים בתא: חגים, פס אירועים רב-יומיים, אירועי יום

const EVENT_COLOR_RGB = {
    cyan: [0, 255, 255],
    yellow: [255, 255, 0],
    orange: [255, 165, 0],
    green: [0, 128, 0],
};

function parseColorRGB(color) {
    if (color == null || color === '') {
        return null;
    }
    const raw = String(color).trim();
    const named = EVENT_COLOR_RGB[raw.toLowerCase()];
    if (named) {
        return named;
    }
    const hex = raw[0] === '#' ? raw.slice(1) : raw;
    if (/^[0-9a-fA-F]{3}$/.test(hex)) {
        return [0, 1, 2].map((index) => parseInt(hex[index] + hex[index], 16));
    }
    if (/^[0-9a-fA-F]{6}$/.test(hex)) {
        return [0, 2, 4].map((index) => parseInt(hex.slice(index, index + 2), 16));
    }
    return null;
}

/** צבע הצ'יפ בלוח: event.color, או צבע האדם למשמרת. */
function resolveEventColor(event, people) {
    if (!event) {
        return '';
    }
    if (event.color) {
        return event.color;
    }
    if (!event.is_shift || event.shift_person_id == null || event.shift_person_id === '') {
        return '';
    }
    const list = people || (typeof shiftUiState !== 'undefined' ? shiftUiState.people : null) || [];
    const person = list.find((item) => String(item.id) === String(event.shift_person_id));
    return (person && person.color) || '';
}

function getColorRGBA(color, alpha) {
    const rgb = parseColorRGB(color);
    const a = alpha === undefined ? 0.4 : alpha;
    if (!rgb) {
        return '0, 0, 0, 0';
    }
    return `${rgb[0]}, ${rgb[1]}, ${rgb[2]}, ${a}`;
}

function eventChipFill(event, alpha, people) {
    const color = resolveEventColor(event, people);
    return color ? `rgba(${getColorRGBA(color, alpha)})` : '';
}

function getMultiDaySegmentRole(dateStr, event, weekDates) {
    const prev = addDaysToDateStr(dateStr, -1);
    const next = addDaysToDateStr(dateStr, 1);
    const continuesFromPrev = weekDates.includes(prev)
        && isDateInRange(prev, event.gregorian_date, event.end_date);
    const continuesToNext = weekDates.includes(next)
        && isDateInRange(next, event.gregorian_date, event.end_date);

    if (!continuesFromPrev && continuesToNext) {
        return 'start';
    }
    if (continuesFromPrev && continuesToNext) {
        return 'middle';
    }
    if (continuesFromPrev && !continuesToNext) {
        return 'end';
    }
    return 'single';
}

function assignMultiDayLanes(multiDayEvents, weekDates) {
    const relevant = multiDayEvents
        .filter((event) => weekDates.some((date) => (
            isDateInRange(date, event.gregorian_date, event.end_date)
        )))
        .sort((a, b) => {
            if (a.gregorian_date !== b.gregorian_date) {
                return a.gregorian_date < b.gregorian_date ? -1 : 1;
            }
            return getEventDurationDays(b) - getEventDurationDays(a);
        });

    const laneEnds = [];
    const eventLanes = new Map();

    for (const event of relevant) {
        const daysInWeek = weekDates.filter((date) => (
            isDateInRange(date, event.gregorian_date, event.end_date)
        ));
        if (daysInWeek.length === 0) {
            continue;
        }

        const startInWeek = daysInWeek[0];
        const endInWeek = daysInWeek[daysInWeek.length - 1];
        let lane = 0;
        while (lane < laneEnds.length && laneEnds[lane] >= startInWeek) {
            lane += 1;
        }

        if (lane === laneEnds.length) {
            laneEnds.push(endInWeek);
        } else {
            laneEnds[lane] = endInWeek;
        }
        eventLanes.set(eventInstanceKey(event), lane);
    }

    return { eventLanes, laneCount: laneEnds.length };
}

function escapeHtml(text) {
    return String(text ?? '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
}

const REPEAT_ICON_SVG = '<svg class="event-repeat-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path fill="currentColor" d="M7 7h10v3l4-4-4-4v3H5v6h2V7zm10 10H7v-3l-4 4 4 4v-3h12v-6h-2v4z"/></svg>';

function eventInstanceKey(event) {
    if (event && event.occurrence_date) {
        return `${event.id}@${event.occurrence_date}`;
    }
    return String(event && event.id);
}

function isGoogleEvent(event) {
    return !!(event && event.gcal_source_id != null && event.gcal_source_id !== '');
}

function googleBadgeHtml(event) {
    if (!isGoogleEvent(event)) {
        return '';
    }
    return '<span class="event-gcal-badge" title="מיומן גוגל">G</span>';
}

function repeatIconHtml(event) {
    if (!event || !event.recurrence_freq) {
        return '';
    }
    const label = typeof formatRecurrenceLabel === 'function' ? formatRecurrenceLabel(event) : '';
    if (!label) {
        return REPEAT_ICON_SVG;
    }
    const safe = typeof escapeHtml === 'function' ? escapeHtml(label) : label;
    return `<span class="event-repeat" title="${safe}">${REPEAT_ICON_SVG}</span>`;
}

function compareEventsByTime(a, b) {
    // אירועים ללא שעה (חגים, משמרות, כל-היום) קודם
    const aHasTime = Boolean(a.time);
    const bHasTime = Boolean(b.time);
    
    if (!aHasTime && !bHasTime) {
        // שניהם ללא שעה: חגים/פרשה/צום (is_jewish), משמרות (is_shift), אחרים
        const aIsJewish = Boolean(a.is_jewish);
        const bIsJewish = Boolean(b.is_jewish);
        const aIsShift = Boolean(a.is_shift);
        const bIsShift = Boolean(b.is_shift);
        
        if (aIsJewish !== bIsJewish) {
            return aIsJewish ? -1 : 1;
        }
        if (aIsShift !== bIsShift) {
            return aIsShift ? -1 : 1;
        }
        return (Number(a.id) || 0) - (Number(b.id) || 0);
    }
    
    // אם רק אחד עם שעה, ללא-שעה קודם
    if (aHasTime !== bHasTime) {
        return aHasTime ? 1 : -1;
    }
    
    // שניהם עם שעה: מיון לפי שעה
    const ta = a.time || '';
    const tb = b.time || '';
    if (ta !== tb) {
        return ta < tb ? -1 : 1;
    }
    return (Number(a.id) || 0) - (Number(b.id) || 0);
}

function formatChipTime(time) {
    const raw = String(time ?? '').trim();
    const match = raw.match(/^(\d{1,2}):(\d{2})/);
    if (!match) {
        return raw;
    }
    return `${Number(match[1])}:${match[2]}`;
}

function shiftDisplayClock(event) {
    if (!event || !event.is_shift || event.time) {
        return '';
    }
    if (event.shift_display_time) {
        return String(event.shift_display_time);
    }
    const label = String(event.shift_label || '').trim();
    if (!['בוקר', 'ערב', 'לילה'].includes(label)) {
        return '';
    }
    const list = (typeof shiftUiState !== 'undefined' && shiftUiState.people) || [];
    const person = list.find((item) => String(item.id) === String(event.shift_person_id));
    const hours = person && person.shift_hours;
    const block = hours && hours[label];
    if (!block || !block.start || !block.end) {
        return '';
    }
    return `${block.start}-${block.end}`;
}

function formatEventTimeRange(event, options = {}) {
    const start = event && event.time;
    if (!start) {
        return shiftDisplayClock(event);
    }
    if (event.end_time) {
        return `${start}-${event.end_time}`;
    }
    return options.compact ? formatChipTime(start) : String(start);
}

function eventTimeLabel(event) {
    const title = String(event.title ?? '');
    const clock = formatEventTimeRange(event, { compact: !event.end_time });
    if (!clock) {
        return title;
    }
    return `${clock} ${title}`.trim();
}

function buildEventItemHtml(event, extraClasses = []) {
    const classes = ['event-item', ...extraClasses];
    const fill = eventChipFill(event);
    if (!fill) {
        classes.push('event-uncolored');
    }
    if (event.time) {
        classes.push('event-timed');
    }

    const style = fill ? `background-color: ${fill}` : '';
    const label = escapeHtml(eventTimeLabel(event));
    const clock = formatEventTimeRange(event, { compact: !event.end_time });
    const timeHtml = clock
        ? `<span class="event-time">${escapeHtml(clock)}</span><span class="event-sep"> </span>`
        : '';
    const title = `${timeHtml}${googleBadgeHtml(event)}${repeatIconHtml(event)}${escapeHtml(event.title ?? '')}`;
    const occurrence = escapeHtml(event.occurrence_date || event.gregorian_date || '');
    const recurring = event.recurrence_freq ? '1' : '0';
    const gcal = isGoogleEvent(event) ? '1' : '0';
    const fullTitle = isGoogleEvent(event) ? `${label} — לעריכה ביומן גוגל` : label;

    return `<div class="${classes.join(' ')}" data-event-id="${event.id}" data-occurrence-date="${occurrence}" data-recurring="${recurring}" data-gcal="${gcal}" title="${escapeHtml(fullTitle)}" style="${style}"><span class="event-title">${title}</span></div>`;
}

function jewishEventHtml(event) {
    const name = String(event.name ?? '');
    const safeType = ['parasha', 'holiday', 'fast'].includes(event.type) ? event.type : 'holiday';
    const color = event.color ? ` style="color: ${event.color}"` : '';
    if (safeType === 'parasha') {
        const prefix = 'פרשת ';
        const hasPrefix = name.startsWith(prefix);
        const shortName = hasPrefix ? name.slice(prefix.length) : name;
        const prefixHtml = hasPrefix ? '<span class="parasha-prefix">פרשת </span>' : '';
        return `<div class="parasha"${color} title="${escapeHtml(name)}">${prefixHtml}<span class="parasha-name">${escapeHtml(shortName)}</span></div>`;
    }
    return `<div class="${safeType}"${color} title="${escapeHtml(name)}">${escapeHtml(name)}</div>`;
}

function cellChipNodes(cell) {
    return [
        ...cell.querySelectorAll('.multi-day-rail .event-item'),
        ...cell.querySelectorAll('.jewish-events-container > div'),
        ...cell.querySelectorAll('.day-content .event-item'),
    ];
}

function makeMoreBadge(hidden) {
    const badge = document.createElement('div');
    badge.className = 'cell-more';
    badge.textContent = `+${hidden}`;
    badge.title = 'כל האירועים';
    badge.setAttribute('role', 'button');
    return badge;
}

/** גובה תיבת התוכן של התא לפי הצפיפות. border-collapse אוכל px אחד מה-height של השורה. */
function cellContentLimit(cell) {
    const raw = getComputedStyle(document.documentElement)
        .getPropertyValue('--week-row-height')
        .trim();
    const cssH = parseFloat(raw);
    if (!Number.isFinite(cssH) || cssH <= 0) {
        return cell.clientHeight;
    }
    const borderTop = parseFloat(getComputedStyle(cell).borderTopWidth) || 0;
    return cssH - borderTop;
}

/** תחתית התוכן הנראה, ביחס לתיבת התוכן של ה-td. */
function cellContentBottom(cell) {
    const box = cell.getBoundingClientRect();
    const borderTop = parseFloat(getComputedStyle(cell).borderTopWidth) || 0;
    const origin = box.top + borderTop;
    let bottom = 0;
    cell.querySelectorAll('.dates-container, .cell-content > *').forEach((el) => {
        if (el.offsetHeight === 0) {
            return;
        }
        bottom = Math.max(bottom, el.getBoundingClientRect().bottom - origin);
    });
    return bottom;
}

function resetChipFit(cell) {
    cell.querySelectorAll('.cell-more').forEach((el) => el.remove());
    cellChipNodes(cell).forEach((el) => {
        el.classList.remove('is-chip-hidden', 'is-one-line');
    });
    cell.classList.remove('is-crowded');
}

/** משאיר את keep הראשונים. אם נשארו מוסתרים — מוסיף "+N". */
function applyChipPrefix(content, hideable, keep) {
    content.querySelectorAll('.cell-more').forEach((el) => el.remove());
    hideable.forEach((el, index) => {
        el.classList.toggle('is-chip-hidden', index >= keep);
    });
    const hidden = hideable.length - keep;
    if (hidden > 0) {
        content.appendChild(makeMoreBadge(hidden));
    }
}

/**
 * "+N" רק בטלפון ובצפיפות. במצב רגיל התא גדל וכל האירועים נשארים.
 * בדסקטופ לא חותכים — גם לא בצפיפות.
 */
function clipsOverflowChips() {
    if (typeof isCompactCalendar !== 'function' || !isCompactCalendar()) {
        return false;
    }
    if (typeof isCompactDensity === 'function') {
        return isCompactDensity();
    }
    return document.documentElement.getAttribute('data-cal-density') === 'compact';
}

/**
 * בטלפון הכותרת עד שתי שורות, וכמה שיותר צ'יפים כאלה נכנסים לגובה.
 * "+N" רק על מה שלא נכנס. אם אף צ'יפ בשתי שורות לא נכנס יחד עם שורת "+N",
 * הצ'יפ הראשון יורד לשורה אחת עם אליפסיס — ואז "+N". אף פעם לא "+N" לבד.
 * פס רב-יומי נשאר שלם כדי שההמשך בתאים השכנים לא יישבר.
 */
function fitCellChips(cell) {
    resetChipFit(cell);

    if (!cell.isConnected) {
        return;
    }
    if (!clipsOverflowChips()) {
        return;
    }

    const limit = cellContentLimit(cell);
    if (limit <= 0) {
        return;
    }
    const content = cell.querySelector('.cell-content');
    const hideable = cellChipNodes(cell).filter((el) => !el.closest('.multi-day-rail'));
    if (!content || hideable.length === 0) {
        return;
    }

    const overflows = () => cellContentBottom(cell) > limit + 1;
    if (!overflows() || hideable.length === 1) {
        return;
    }

    for (let keep = hideable.length - 1; keep >= 1; keep -= 1) {
        applyChipPrefix(content, hideable, keep);
        if (!overflows()) {
            return;
        }
    }

    const first = hideable[0];
    if (first.querySelector('.event-title') || first.matches('.holiday, .parasha, .fast')) {
        first.classList.add('is-one-line');
    }
    applyChipPrefix(content, hideable, 1);
}

function fitWeekRowChips(row) {
    if (!row) {
        return;
    }
    row.querySelectorAll('td[data-date]').forEach((cell) => fitCellChips(cell));
}

function fitRenderedWeekChips() {
    const body = typeof infiniteCalendar !== 'undefined' && infiniteCalendar.body;
    if (!body) {
        return;
    }
    for (const row of body.rows) {
        fitWeekRowChips(row);
    }
    if (infiniteCalendar.stream) {
        infiniteCalendar.chipFitWidth = infiniteCalendar.stream.clientWidth;
    }
}

function trimCellChips(cell) {
    fitCellChips(cell);
}

function renderMultiDayRail(cell, date, multiDayEvents, eventLanes, weekDates) {
    const rail = cell.querySelector('.multi-day-rail');
    if (!rail) {
        return;
    }

    const laneHtml = new Map();

    for (const event of multiDayEvents) {
        if (!isDateInRange(date, event.gregorian_date, event.end_date)) {
            continue;
        }

        const lane = eventLanes.get(eventInstanceKey(event));
        if (lane === undefined) {
            continue;
        }

        const role = getMultiDaySegmentRole(date, event, weekDates);
        laneHtml.set(lane, buildEventItemHtml(event, [
            'event-multi',
            `event-multi-${role}`,
        ]));
    }

    if (laneHtml.size === 0) {
        rail.innerHTML = '';
        return;
    }

    const maxLaneToday = Math.max(...laneHtml.keys());
    const lanes = [];
    for (let lane = 0; lane <= maxLaneToday; lane += 1) {
        lanes.push(
            laneHtml.get(lane)
            || '<div class="event-lane-spacer" aria-hidden="true"></div>'
        );
    }

    rail.innerHTML = lanes.join('');
}

function paintCellEvents(cell, date, jewishByDate, multiDayEvents, singleDayEvents, eventLanes, weekDates) {
    const jewishEvents = jewishByDate[date] || [];
    const jewishContainer = cell.querySelector('.jewish-events-container');
    if (jewishEvents.length > 0) {
        const sortedEvents = [...jewishEvents].sort((a, b) => {
            const order = { parasha: 1, holiday: 2, fast: 3 };
            return (order[a.type] || 9) - (order[b.type] || 9);
        });
        jewishContainer.innerHTML = sortedEvents.map(jewishEventHtml).join('');
    } else {
        jewishContainer.innerHTML = '';
    }

    renderMultiDayRail(cell, date, multiDayEvents, eventLanes, weekDates);

    const dayEvents = singleDayEvents
        .filter((event) => isDateInRange(date, event.gregorian_date, event.end_date))
        .sort(compareEventsByTime);
    const contentContainer = cell.querySelector('.day-content');
    contentContainer.innerHTML = dayEvents.length > 0
        ? dayEvents.map((event) => buildEventItemHtml(event)).join('')
        : '';

    trimCellChips(cell);
}
