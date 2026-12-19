/* Static SQLite/WASM viewer: reviewed filing excerpts and separately marked OCR hints. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const context = $('context');
  const showContext = $('context-show');
  const closeContext = $('context-close');
  const contextKey = 'afd-beweise:context:v1';
  function displayContext(visible, userAction = false) {
    context.hidden = !visible;
    showContext.hidden = visible;
    closeContext.hidden = !visible;
    if (!userAction) return;
    (visible ? closeContext : showContext).focus();
    try {
      if (visible) localStorage.removeItem(contextKey);
      else localStorage.setItem(contextKey, 'closed');
    } catch { /* Without storage the choice lasts until reload. */ }
  }
  let dismissed = false;
  try { dismissed = localStorage.getItem(contextKey) === 'closed'; } catch { /* Show by default. */ }
  displayContext(!dismissed);
  showContext.addEventListener('click', () => displayContext(true, true));
  closeContext.addEventListener('click', () => displayContext(false, true));

  const info = $('date-info');
  const help = $('date-help');
  const tip = info.parentElement;
  function showHelp() {
    help.hidden = false;
    help.style.transform = '';
    const below = tip.getBoundingClientRect().top < help.offsetHeight + 8;
    help.style.top = below ? '100%' : 'auto';
    help.style.bottom = below ? 'auto' : '100%';
    const rect = help.getBoundingClientRect();
    const shift = Math.min(0, document.documentElement.clientWidth - 8 - rect.right);
    help.style.transform = `translateX(${Math.max(8 - rect.left, shift)}px)`;
  }
  function hideHelp() { help.hidden = true; }
  let hovering = false;
  let keyboardFocus = false;
  tip.addEventListener('pointerenter', event => {
    if (event.pointerType !== 'mouse') return;
    hovering = true;
    showHelp();
  });
  tip.addEventListener('pointerleave', event => {
    if (event.pointerType !== 'mouse') return;
    hovering = false;
    if (!keyboardFocus) hideHelp();
  });
  info.addEventListener('focus', () => {
    keyboardFocus = info.matches(':focus-visible');
    if (keyboardFocus) showHelp();
  });
  info.addEventListener('blur', () => {
    keyboardFocus = false;
    if (!hovering) hideHelp();
  });
  info.addEventListener('click', event => {
    if (event.detail && !help.hidden && !matchMedia('(hover: hover)').matches) hideHelp();
    else showHelp();
  });
  document.addEventListener('pointerdown', event => { if (!tip.contains(event.target)) hideHelp(); });
  document.addEventListener('keydown', event => { if (event.key === 'Escape') hideHelp(); });
  window.addEventListener('resize', hideHelp);

  let db = null;
  let totalPages = 0;
  let offset = 0;
  let entryOffset = 0;
  let hasCandidates = false;
  let hasProgress = false;
  let viewerPage = 0;
  let viewerZoom = 1;
  const batch = 24;
  const entryBatch = 24;
  const activeCandidates = "c.status IN ('ocr_unverified','citation_checked','needs_adjudication')";
  const sourcePattern = /^https:\/\/can-puvg-dfssae-ddlrt\.lovable\.app\/__l5e\/assets-v1\/[a-f0-9-]+\/page-\d{3}\.webp$/;
  const reportBase = 'https://github.com/al-munazzim/afd-beweise/issues/new';

  function query(sql, params = []) {
    const statement = db.prepare(sql);
    try {
      statement.bind(params);
      const rows = [];
      while (statement.step()) rows.push(statement.getAsObject());
      return rows;
    } finally { statement.free(); }
  }
  const setStat = (id, value) => { $(id).textContent = Number(value).toLocaleString('de-DE'); };
  const sourceLink = row => row && sourcePattern.test(row.url) ? row.url : null;
  const element = (tag, text, className) => {
    const node = document.createElement(tag);
    node.textContent = text;
    if (className) node.className = className;
    return node;
  };

  function reportLink(fields) {
    const params = new URLSearchParams({template: 'fundstelle-korrigieren.yml'});
    for (const [key, value] of Object.entries(fields)) {
      if (value !== null && value !== undefined && value !== '') params.set(key, String(value));
    }
    const a = element('a', 'Fehler zu diesem Eintrag melden (GitHub)', 'report-link');
    a.href = `${reportBase}?${params.toString()}`;
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    return a;
  }

  function showViewerPage(pageNumber) {
    if (!db || !Number.isInteger(pageNumber) || pageNumber < 1 || pageNumber > totalPages) return;
    const [page] = query('SELECT source_url AS url FROM pages WHERE page=?', [pageNumber]);
    const url = sourceLink(page);
    if (!url) {
      $('viewer-status').textContent = `Seite ${pageNumber}: kein gültiger Bildlink.`;
      return;
    }
    viewerPage = pageNumber;
    $('viewer-title').textContent = `Schriftsatz · Viewer-Seite ${viewerPage} von ${totalPages}`;
    $('viewer-status').textContent = `Seite ${viewerPage} wird geladen …`;
    $('viewer-prev').disabled = viewerPage === 1;
    $('viewer-next').disabled = viewerPage === totalPages;
    $('viewer-source').href = url;
    const image = $('viewer-image');
    image.alt = `Schriftsatzbild, Viewer-Seite ${viewerPage}`;
    image.removeAttribute('src');
    image.src = url;
    $('viewer-scroll').scrollTo(0, 0);
  }

  function openViewer(pageNumber) {
    if (!db || !Number.isInteger(pageNumber) || pageNumber < 1 || pageNumber > totalPages) return;
    if (!$('page-viewer').open) {
      viewerZoom = 1;
      $('viewer-image').style.width = '100%';
      $('viewer-zoom').textContent = 'Vergrößerung: 100 %';
      $('page-viewer').showModal();
    }
    showViewerPage(pageNumber);
  }

  function viewerButton(pageNumber, label) {
    const button = element('button', label, 'viewer-open');
    button.type = 'button';
    button.addEventListener('click', () => openViewer(pageNumber));
    return button;
  }

  function renderPages() {
    const rows = hasProgress
      ? query(`SELECT p.page, p.source_url AS url, p.sha256, pr.ocr_anchor_count, pr.indexed_ocr_count,
          pr.image_checked_count, pr.full_review_status FROM pages p
          LEFT JOIN page_progress pr ON pr.page=p.page ORDER BY p.page LIMIT ? OFFSET ?`, [batch, offset])
      : query('SELECT page, source_url AS url, sha256 FROM pages ORDER BY page LIMIT ? OFFSET ?', [batch, offset]);
    const list = $('pages');
    list.replaceChildren();
    for (const row of rows) {
      if (!sourceLink(row)) continue;
      const li = document.createElement('li');
      li.append(viewerButton(row.page, `Seite ${row.page} im Seitenbrowser öffnen`));
      if (hasProgress) {
        li.append(element('small', `OCR-Anker: ${row.ocr_anchor_count ?? 0} · OCR-Hinweise indexiert: ${row.indexed_ocr_count ?? 0} · Fundstellen am Bild geprüft: ${row.image_checked_count ?? 0}`));
        li.append(element('small', row.full_review_status === 'complete' ? 'Gesamte Seite: vollständig geprüft' : 'Gesamte Seite: nicht vollständig geprüft'));
      } else {
        li.append(element('small', 'Seitenprüfung: noch nicht dokumentiert'));
      }
      li.append(element('small', `SHA-256: ${row.sha256.slice(0, 16)}…`));
      list.append(li);
    }
    $('status').textContent = `${totalPages} Seiten in SQLite · Anzeige ${offset + 1}–${Math.min(offset + batch, totalPages)}`;
    $('prev').disabled = offset === 0;
    $('next').disabled = offset + batch >= totalPages;
  }

  function populateFacets() {
    const specs = [
      ['actor', 'SELECT a.id AS value, a.name AS label, COUNT(DISTINCT ea.evidence_id) AS n FROM actors a JOIN evidence_actors ea ON ea.actor_id=a.id GROUP BY a.id ORDER BY a.name'],
      ['source-type', 'SELECT s.type AS value, s.type AS label, COUNT(DISTINCT es.evidence_id) AS n FROM sources s JOIN evidence_sources es ON es.source_id=s.id GROUP BY s.type ORDER BY s.type'],
      ['platform', 'SELECT s.platform AS value, s.platform AS label, COUNT(DISTINCT es.evidence_id) AS n FROM sources s JOIN evidence_sources es ON es.source_id=s.id WHERE s.platform IS NOT NULL GROUP BY s.platform ORDER BY s.platform'],
      ['publisher', 'SELECT a.id AS value, a.name AS label, COUNT(DISTINCT es.evidence_id) AS n FROM sources s JOIN actors a ON a.id=s.publisher_actor_id JOIN evidence_sources es ON es.source_id=s.id GROUP BY a.id ORDER BY a.name'],
      ['topic', 'SELECT t.id AS value, t.label AS label, COUNT(DISTINCT et.evidence_id) AS n FROM topics t JOIN evidence_topics et ON et.topic_id=t.id GROUP BY t.id ORDER BY t.label']
    ];
    for (const [id, sql] of specs) {
      for (const row of query(sql)) {
        const option = element('option', `${row.label} (${row.n})`);
        option.value = row.value;
        $(id).append(option);
      }
    }
  }

  // SQLite's built-in lower() only folds ASCII; preserve German case-insensitive search.
  function germanLower(column) {
    return `lower(replace(replace(replace(replace(${column}, 'Ä', 'ä'), 'Ö', 'ö'), 'Ü', 'ü'), 'ẞ', 'ß'))`;
  }

  function exhibitNumber(needle) {
    const match = needle.match(/^(?:beleg\s*(?:nr\.?|nummer)?\s*[:#-]?\s*)?(\d+[a-z*]?)$/i);
    return match ? match[1] : null;
  }

  function filters() {
    const where = [];
    const args = [];
    const needle = $('search').value.trim().slice(0, 100).toLocaleLowerCase('de');
    if (needle) {
      const number = exhibitNumber(needle);
      where.push(`(instr(${germanLower('e.quote')},?)>0 OR instr(${germanLower('e.claim_in_filing')},?)>0
        OR EXISTS(SELECT 1 FROM evidence_actors ea JOIN actors a ON a.id=ea.actor_id
          WHERE ea.evidence_id=e.id AND instr(${germanLower('a.name')},?)>0)
        OR EXISTS(SELECT 1 FROM evidence_actors ea JOIN actor_aliases aa ON aa.actor_id=ea.actor_id
          WHERE ea.evidence_id=e.id AND instr(${germanLower('aa.alias')},?)>0)
        OR EXISTS(SELECT 1 FROM evidence_sources es JOIN sources s ON s.id=es.source_id
          WHERE es.evidence_id=e.id AND instr(${germanLower('s.title')},?)>0)
        OR EXISTS(SELECT 1 FROM unnumbered_citations uc WHERE uc.evidence_id=e.id
          AND instr(${germanLower('uc.reference_text')},?)>0)
        ${number === null ? '' : 'OR EXISTS(SELECT 1 FROM filing_citations fc WHERE fc.evidence_id=e.id AND fc.beleg_number=?)'})`);
      args.push(needle, needle, needle, needle, needle, needle);
      if (number !== null) args.push(number);
    }
    if ($('actor').value) {
      where.push('EXISTS(SELECT 1 FROM evidence_actors ea WHERE ea.evidence_id=e.id AND ea.actor_id=?)');
      args.push($('actor').value);
    }
    const sourceParts = [];
    const sourceArgs = [];
    for (const [control, field] of [['source-type', 'type'], ['platform', 'platform']]) {
      if ($(control).value) {
        sourceParts.push(`s.${field}=?`);
        sourceArgs.push($(control).value);
      }
    }
    if ($('publisher').value) {
      sourceParts.push('s.publisher_actor_id=?');
      sourceArgs.push($('publisher').value);
    }
    if ($('topic').value) {
      where.push('EXISTS(SELECT 1 FROM evidence_topics et WHERE et.evidence_id=e.id AND et.topic_id=?)');
      args.push($('topic').value);
    }
    const bounds = [['from-year', '>=', '-01-01'], ['to-year', '<=', '-12-31']];
    for (const [id, operator, suffix] of bounds) {
      const raw = $(id).value;
      if (!raw) continue;
      const year = Number(raw);
      if (!Number.isInteger(year) || year < 1900 || year > 2100) return null;
      if ($('date-field').value === 'source') {
        sourceParts.push(`s.published_on ${operator} ?`);
        sourceArgs.push(`${year}${suffix}`);
      } else {
        const column = id === 'from-year' ? 'occurred_end' : 'occurred_start';
        where.push(`e.${column} IS NOT NULL AND e.${column} ${operator} ?`);
        args.push(`${year}${suffix}`);
      }
    }
    if (sourceParts.length) {
      where.push(`EXISTS(SELECT 1 FROM evidence_sources es JOIN sources s ON s.id=es.source_id WHERE es.evidence_id=e.id AND ${sourceParts.join(' AND ')})`);
      args.push(...sourceArgs);
    }
    if ($('from-year').value && $('to-year').value && Number($('from-year').value) > Number($('to-year').value)) return null;
    return {sql: where.length ? 'WHERE ' + where.join(' AND ') : '', args, sourceParts, sourceArgs, dateField: $('date-field').value};
  }

  function candidateFilter() {
    if (!hasCandidates || $('review-status').value === 'image_reviewed' || ['actor', 'source-type', 'platform', 'publisher', 'topic', 'from-year', 'to-year'].some(id => $(id).value)) return null;
    const needle = $('search').value.trim().slice(0, 100).toLocaleLowerCase('de');
    const number = exhibitNumber(needle);
    const status = $('review-status').value;
    const filter = needle
      ? {sql: `(instr(${germanLower('c.ocr_excerpt')},?)>0 OR CAST(c.viewer_page AS TEXT)=?${number === null ? '' : ' OR c.beleg_number=?'})`,
         args: number === null ? [needle, needle] : [needle, needle, number]}
      : {sql: '1=1', args: []};
    return status ? {sql: `c.status=? AND (${filter.sql})`, args: [status, ...filter.args]} : filter;
  }

  function renderTimeline(current, reviewedTotal, candidateTotal) {
    const list = $('timeline');
    list.replaceChildren();
    const sourceYear = current.dateField === 'source';
    const sourceConditions = current.sourceParts.length ? ` AND ${current.sourceParts.join(' AND ')}` : '';
    const yearExpression = sourceYear
      ? `substr((SELECT MIN(s.published_on) FROM evidence_sources es JOIN sources s ON s.id=es.source_id
          WHERE es.evidence_id=e.id${sourceConditions}), 1, 4)`
      : 'substr(e.occurred_start, 1, 4)';
    // SELECT placeholders precede WHERE placeholders, hence this parameter order.
    const params = sourceYear ? [...current.sourceArgs, ...current.args] : current.args;
    const years = reviewedTotal ? query(`SELECT ${yearExpression} AS year, COUNT(*) AS n FROM evidence e ${current.sql}
      GROUP BY year ORDER BY year IS NULL, year`, params) : [];
    if (candidateTotal) {
      const unknown = years.find(row => !row.year);
      if (unknown) unknown.n += candidateTotal;
      else years.push({year: null, n: candidateTotal});
    }
    const max = Math.max(1, ...years.map(row => row.n));
    $('timeline-description').textContent = sourceYear
      ? 'Jahr der frühesten passenden Quellenveröffentlichung laut Schriftsatz; alle aktuellen Suchfilter gelten. OCR-Verweise ohne gesicherte Quellendatierung erscheinen unter „Ohne Jahr“ – auch wenn die Belegzeile Datumsfragmente enthält oder bereits am Bild angesehen wurde.'
      : 'Startjahr des Vorgangs laut Schriftsatz; alle aktuellen Suchfilter gelten. OCR-Verweise ohne gesicherte Vorgangsdatierung erscheinen unter „Ohne Jahr“ – auch wenn die Belegzeile Datumsfragmente enthält oder bereits am Bild angesehen wurde.';
    if (!reviewedTotal && !candidateTotal) {
      list.append(element('li', 'Keine Treffer für den Zeitstrahl.'));
      return;
    }
    for (const row of years) {
      const year = row.year || 'Ohne Jahr';
      const item = document.createElement('li');
      item.setAttribute('aria-label', `${year}: ${row.n} Fundstelle${row.n === 1 ? '' : 'n'}`);
      item.append(element('span', year));
      const track = element('span', '', 'timeline-track');
      const bar = element('span', '', 'timeline-bar');
      bar.style.width = `${Math.max(2, 100 * row.n / max)}%`;
      bar.setAttribute('aria-hidden', 'true');
      track.append(bar);
      item.append(track, element('strong', String(row.n), 'timeline-count'));
      list.append(item);
    }
  }

  function renderEntries() {
    const current = filters();
    if (!current) {
      $('database-summary').textContent = 'Aktuelle Suche: ungültiger Zeitraum.';
      $('entries').replaceChildren();
      $('timeline').replaceChildren();
      $('timeline-description').textContent = 'Ungültiger Zeitraum.';
      $('entry-status').textContent = 'Ungültiger Zeitraum. Bitte Jahreszahlen von 1900 bis 2100 in aufsteigender Reihenfolge eingeben.';
      $('entry-page-status').textContent = 'Ungültiger Zeitraum';
      $('entry-prev').disabled = true;
      $('entry-next').disabled = true;
      return;
    }
    const reviewedTotal = ['ocr_unverified', 'citation_checked', 'needs_adjudication'].includes($('review-status').value) ? 0
      : query(`SELECT COUNT(*) AS n FROM evidence e ${current.sql}`, current.args)[0].n;
    const candidateQuery = candidateFilter();
    const byStatus = candidateQuery
      ? query(`SELECT c.status, COUNT(*) AS n FROM ocr_candidates c WHERE ${activeCandidates} AND ${candidateQuery.sql} GROUP BY c.status`, candidateQuery.args) : [];
    const candidateTotal = byStatus.reduce((n, row) => n + row.n, 0);
    const total = reviewedTotal + candidateTotal;
    const labels = {citation_checked: 'geprüfte Verweise ohne eigenes Zitat', needs_adjudication: 'offene Zuordnungen', ocr_unverified: 'ungeprüfte OCR-Verweise'};
    const summary = [`${reviewedTotal.toLocaleString('de-DE')} Fundstellen`, ...byStatus.map(row => `${row.n} ${labels[row.status]}`)];
    $('database-summary').textContent = `Aktuelle Suche: ${total.toLocaleString('de-DE')} Treffer = ${summary.join(' + ')}.`;
    if (entryOffset >= total) entryOffset = Math.max(0, Math.ceil(total / entryBatch) - 1) * entryBatch;
    renderTimeline(current, reviewedTotal, candidateTotal);
    const rows = reviewedTotal && entryOffset < reviewedTotal
      ? query(`SELECT e.* FROM evidence e ${current.sql} ORDER BY e.occurred_start DESC, e.id LIMIT ? OFFSET ?`, [...current.args, entryBatch, entryOffset]) : [];
    const candidateLimit = entryBatch - rows.length;
    const candidates = candidateQuery && candidateLimit > 0 && entryOffset + rows.length < total
      ? query(`SELECT c.* FROM ocr_candidates c WHERE ${activeCandidates} AND ${candidateQuery.sql}
          ORDER BY c.viewer_page, c.id LIMIT ? OFFSET ?`,
          [...candidateQuery.args, candidateLimit, Math.max(0, entryOffset - reviewedTotal)]) : [];
    $('entries').replaceChildren();
    for (const row of rows) {
      const li = document.createElement('li');
      li.append(element('span', 'Am Seitenbild geprüfte Fundstelle · Primärquelle nicht automatisch geprüft', 'badge'));
      li.append(document.createElement('br'));
      const actors = query('SELECT a.name, ea.role FROM evidence_actors ea JOIN actors a ON a.id=ea.actor_id WHERE ea.evidence_id=? ORDER BY a.name', [row.id]);
      const roles = {speaker: 'Sprecher/in', attributed_author: 'zugeschriebene/r Urheber/in', mentioned: 'erwähnt', publisher: 'Herausgeber'};
      li.append(element('strong', actors.map(a => `${a.name} (${roles[a.role] || a.role})`).join(', ') || 'Ohne Akteur'));
      li.append(element('p', `Zitat laut Schriftsatz: „${row.quote}“`));
      li.append(element('p', `Einordnung im Schriftsatz: ${row.claim_in_filing}`));
      if (row.editorial_assessment) li.append(element('p', `Eigene Einordnung: ${row.editorial_assessment}`));
      const sourceRows = query(`SELECT s.*, a.name AS publisher FROM evidence_sources es JOIN sources s ON s.id=es.source_id
        LEFT JOIN actors a ON a.id=s.publisher_actor_id WHERE es.evidence_id=? ORDER BY s.id`, [row.id]);
      for (const source of sourceRows) {
        const date = source.published_on || 'Datum unbekannt';
        const provenance = `Quelle: ${source.title} · ${source.type} · ${source.platform || 'Plattform unbekannt'} · Herausgeber: ${source.publisher || 'unbekannt'}${source.identifier ? ' · Kennung: ' + source.identifier : ''} · vom ${date} · abgerufen ${source.accessed_on || 'unbekannt'} · ${source.verification === 'primary_checked' ? 'Primärquelle geprüft' : 'nur laut Schriftsatz'}`;
        li.append(element('p', provenance, 'muted'));
        if (source.url && /^https:\/\//.test(source.url)) {
          const a = element('a', 'Primärquelle'); a.href = source.url; a.target = '_blank'; a.rel = 'noopener noreferrer'; li.append(a, document.createTextNode(' '));
        }
        if (source.archive_url && /^https:\/\//.test(source.archive_url)) {
          const a = element('a', 'Archiv'); a.href = source.archive_url; a.target = '_blank'; a.rel = 'noopener noreferrer'; li.append(a, document.createTextNode(' '));
        }
      }
      const citations = query('SELECT collection,collection_date,beleg_number,viewer_page FROM filing_citations WHERE evidence_id=? ORDER BY viewer_page', [row.id]);
      for (const citation of citations) {
        li.append(element('p', `Schriftsatz-Beleg: ${citation.collection} ${citation.collection_date || ''}, Nr. ${citation.beleg_number}`, 'muted'));
      }
      const unnumbered = query('SELECT viewer_page,reference_kind,reference_text FROM unnumbered_citations WHERE evidence_id=? ORDER BY viewer_page', [row.id]);
      for (const citation of unnumbered) {
        const kindLabel = {parliamentary_record: 'Parlamentsprotokoll', parliamentary_document: 'Parlamentsdrucksache', party_program: 'Parteiprogramm', expert_report: 'Gutachten (Sekundärreferenz)', filing_screenshot: 'Screenshot im Schriftsatz'}[citation.reference_kind];
        li.append(element('p', `Quellenverweis ohne Belegnummer (${kindLabel}): ${citation.reference_text} · Dokumentseite ${citation.viewer_page}`, 'muted'));
      }
      li.append(element('p', `Vorgang: ${row.occurred_start || 'Datum unbekannt'}${row.occurred_end && row.occurred_end !== row.occurred_start ? ' bis ' + row.occurred_end : ''} (${row.date_basis === 'primary_checked' ? 'Primärquelle' : 'laut Schriftsatz'})`, 'muted'));
      if (row.notes) li.append(element('p', `Prüfhinweis: ${row.notes}`, 'muted'));
      const evidencePages = query('SELECT p.page,p.source_url AS url FROM evidence_pages ep JOIN pages p ON p.page=ep.page WHERE ep.evidence_id=? ORDER BY p.page', [row.id]);
      for (const page of evidencePages) {
        if (!sourceLink(page)) continue;
        li.append(viewerButton(page.page, `Schriftsatz: Seite ${page.page}`), document.createTextNode(' '));
      }
      const firstCitation = citations[0];
      const reportPage = evidencePages.find(page => page.page === (firstCitation?.viewer_page ?? unnumbered[0]?.viewer_page)) || evidencePages[0];
      li.append(reportLink({'fundstelle-id': row.id,
        ...(citations.length ? {belegnummer: [...new Set(citations.map(c => c.beleg_number))].join(', ')} : {}),
        'viewer-seite': reportPage?.page, seitenbild: sourceLink(reportPage)}));
      $('entries').append(li);
    }
    for (const candidate of candidates) {
      const li = document.createElement('li');
      li.className = 'candidate';
      const state = candidate.status === 'citation_checked' ? 'Belegzeile am Seitenbild geprüft · kein eigenständiges Zitat'
        : candidate.status === 'needs_adjudication' ? 'Bild angesehen · Zuordnung offen'
          : 'OCR-Kandidat · nicht am Bild geprüft';
      li.append(element('span', state, 'badge unverified'));
      li.append(element('p', `OCR-Ausschnitt (${candidate.status === 'ocr_unverified' ? 'nicht am Seitenbild geprüft' : 'Wortlaut hier nicht als eigenständiges Zitat freigegeben'}; keine gesicherte Akteurs- oder Datumszuordnung): ${candidate.ocr_excerpt || 'Kein Ausschnitt vorhanden'}`));
      if (candidate.review_note) li.append(element('p', `Prüfentscheidung vom ${candidate.reviewed_on}: ${candidate.review_note}`, 'muted'));
      li.append(element('p', `Belegnummer laut OCR-Index: ${candidate.beleg_number || 'unbekannt'} · Dokumentseite: ${candidate.viewer_page}`, 'muted'));
      const [page] = query('SELECT page, source_url AS url FROM pages WHERE page=?', [candidate.viewer_page]);
      if (sourceLink(page)) {
        li.append(viewerButton(page.page, `Seitenbild ${page.page} zur eigenen Prüfung öffnen`));
      }
      li.append(reportLink({'anker-id': candidate.id, belegnummer: candidate.beleg_number,
        'viewer-seite': candidate.viewer_page, seitenbild: sourceLink(page)}));
      $('entries').append(li);
    }
    const displayed = rows.length + candidates.length;
    $('entry-status').textContent = total
      ? `${total.toLocaleString('de-DE')} Treffer${total > displayed ? ` · ${entryOffset + 1}–${entryOffset + displayed}` : ''}`
      : 'Keine Fundstellen zu dieser Suche.';
    $('entry-page-status').textContent = total ? `Seite ${Math.floor(entryOffset / entryBatch) + 1} von ${Math.ceil(total / entryBatch)}` : 'Keine Treffer';
    $('entry-prev').disabled = entryOffset === 0;
    $('entry-next').disabled = entryOffset + entryBatch >= total;
  }

  $('entry-prev').addEventListener('click', () => { entryOffset = Math.max(0, entryOffset - entryBatch); renderEntries(); $('entry-status').scrollIntoView(); });
  $('entry-next').addEventListener('click', () => { entryOffset += entryBatch; renderEntries(); $('entry-status').scrollIntoView(); });
  $('prev').addEventListener('click', () => { offset = Math.max(0, offset - batch); renderPages(); });
  $('next').addEventListener('click', () => { offset += batch; renderPages(); });
  $('viewer-close').addEventListener('click', () => $('page-viewer').close());
  $('viewer-prev').addEventListener('click', () => showViewerPage(viewerPage - 1));
  $('viewer-next').addEventListener('click', () => showViewerPage(viewerPage + 1));
  $('viewer-image').addEventListener('load', event => {
    if (event.target.src === $('viewer-source').href) $('viewer-status').textContent = `Seite ${viewerPage} geladen. Bildnachbarseiten mit den Pfeiltasten oder Schaltflächen öffnen.`;
  });
  $('viewer-image').addEventListener('error', event => {
    if (event.target.src === $('viewer-source').href) $('viewer-status').textContent = 'Seitenbild konnte nicht geladen werden. „Originalbild öffnen“ als Alternative verwenden.';
  });
  $('page-viewer').addEventListener('close', () => { $('viewer-image').removeAttribute('src'); viewerPage = 0; });
  $('page-viewer').addEventListener('keydown', event => {
    if (event.target.matches('input, textarea, select')) return;
    if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
      event.preventDefault();
      showViewerPage(viewerPage + (event.key === 'ArrowLeft' ? -1 : 1));
    }
  });
  $('viewer-zoom').addEventListener('click', () => {
    viewerZoom = viewerZoom === 1 ? 1.5 : viewerZoom === 1.5 ? 2 : 1;
    $('viewer-image').style.width = `${viewerZoom * 100}%`;
    $('viewer-zoom').textContent = `Vergrößerung: ${Math.round(viewerZoom * 100)} %`;
  });
  $('open').addEventListener('click', () => {
    const number = Number($('page').value);
    if (!Number.isInteger(number) || number < 1 || number > totalPages || !db) {
      $('status').textContent = 'Bitte eine gültige Seitenzahl von 1 bis 682 eingeben.';
      return;
    }
    openViewer(number);
  });
  for (const id of ['search', 'review-status', 'actor', 'source-type', 'platform', 'publisher', 'topic', 'date-field', 'from-year', 'to-year']) {
    $(id).addEventListener(id === 'search' || id.endsWith('year') ? 'input' : 'change', () => { if (db) { entryOffset = 0; renderEntries(); } });
  }
  Promise.all([
    initSqlJs({locateFile: filename => `vendor/sql.js/${filename}`}),
    fetch('data/afd.sqlite?v=9b00131c3439').then(response => { if (!response.ok) throw Error('SQLite nicht verfügbar'); return response.arrayBuffer(); })
  ]).then(([SQL, bytes]) => {
    db = new SQL.Database(new Uint8Array(bytes));
    totalPages = query('SELECT COUNT(*) AS n FROM pages')[0].n;
    if (totalPages !== 682 || query('PRAGMA integrity_check')[0].integrity_check !== 'ok') throw Error('Ungültige Datenbank');
    const tables = query("SELECT name FROM sqlite_master WHERE type='table' AND name IN ('ocr_candidates','page_progress')").map(row => row.name);
    hasCandidates = tables.includes('ocr_candidates');
    hasProgress = tables.includes('page_progress');
    const checked = query('SELECT COUNT(*) AS n FROM evidence')[0].n;
    const candidateCounts = hasCandidates ? query("SELECT status, COUNT(*) AS n FROM ocr_candidates GROUP BY status") : [];
    const counts = Object.fromEntries(candidateCounts.map(row => [row.status, row.n]));

    const indexed = hasCandidates ? query('SELECT COUNT(*) AS n FROM ocr_candidates')[0].n : 0;
    const decided = (counts.image_reviewed || 0) + (counts.citation_checked || 0) + (counts.needs_adjudication || 0) + (counts.rejected || 0);
    const detected = hasProgress ? query('SELECT COALESCE(SUM(ocr_anchor_count),0) AS n FROM page_progress')[0].n : 0;
    if (hasCandidates && indexed !== decided + (counts.ocr_unverified || 0)) throw Error('OCR-Statuszahlen widersprüchlich');
    if (hasProgress && hasCandidates && detected < indexed) throw Error('OCR-Inventar widersprüchlich');
    const hints = indexed - (counts.image_reviewed || 0) - (counts.rejected || 0);
    setStat('stat-search-total', checked + hints);
    setStat('stat-search-hints', hints);
    setStat('stat-pages-total', totalPages);
    setStat('stat-evidence-total', checked);
    setStat('stat-search-quotes', checked);
    setStat('stat-evidence-image-discovery', query('SELECT COUNT(*) AS n FROM page_discovery_evidence')[0].n);
    const pagesWithEvidence = query('SELECT COUNT(DISTINCT page) AS n FROM evidence_pages')[0].n;
    setStat('stat-pages-with-evidence', pagesWithEvidence);
    // Disjoint sighting lanes; neither is full-page completion or quote approval.
    const qcSighted = query('SELECT COUNT(*) AS n FROM page_discovery_scans')[0].n;
    const singleSighted = query('SELECT COUNT(*) AS n FROM page_single_read_sightings')[0].n;
    setStat('stat-pages-discovery-sighted', qcSighted + singleSighted);
    setStat('stat-pages-discovery-qc', qcSighted);
    setStat('stat-pages-discovery-single', singleSighted);
    if (hasCandidates) {
      setStat('stat-anchors-indexed', indexed);
      setStat('stat-anchors-promoted', counts.image_reviewed || 0);
      setStat('stat-anchors-citation', counts.citation_checked || 0);
      setStat('stat-anchors-open', counts.needs_adjudication || 0);
      setStat('stat-anchors-rejected', counts.rejected || 0);
      setStat('stat-anchors-pending', counts.ocr_unverified || 0);
      setStat('stat-anchors-reviewed', decided);
      setStat('stat-pages-anchor-reviewed', query("SELECT COUNT(DISTINCT viewer_page) AS n FROM ocr_candidates WHERE status IN ('image_reviewed','citation_checked','needs_adjudication','rejected')")[0].n);
    }
    if (hasProgress) {
      const progress = query(`SELECT COUNT(*) AS documented, COUNT(CASE WHEN full_review_status='complete' THEN 1 END) AS fully,
        COALESCE(SUM(ocr_anchor_count),0) AS anchors, COALESCE(SUM(indexed_ocr_count),0) AS indexed,
        COALESCE(SUM(image_checked_count),0) AS checked FROM page_progress`)[0];
      $('coverage-status').textContent = `${pagesWithEvidence} von ${totalPages} Seiten haben mindestens eine Fundstelle. Für ${progress.fully} Seiten ist eine vollständige Prüfung dokumentiert.`;
      const pagesWithAnchors = query('SELECT COUNT(*) AS n FROM page_progress WHERE ocr_anchor_count > 0')[0].n;
      if (progress.documented !== totalPages || progress.anchors !== detected || pagesWithAnchors > totalPages) throw Error('Seiteninventar widersprüchlich');
      setStat('stat-pages-with-anchors', pagesWithAnchors);
      setStat('stat-pages-without-anchors', totalPages - pagesWithAnchors);
      setStat('stat-pages-complete', query("SELECT COUNT(*) AS n FROM page_progress WHERE full_review_status='complete'")[0].n);
      setStat('stat-anchors-total', progress.anchors);
      if (hasCandidates) setStat('stat-anchors-not-indexed', progress.anchors - query('SELECT COUNT(*) AS n FROM ocr_candidates')[0].n);
    } else {
      $('coverage-status').textContent = `${totalPages} Dokumentseiten · Seitenweiser Prüfstand noch nicht dokumentiert`;
    }
    populateFacets();
    renderPages();
    renderEntries();
  }).catch(error => {
    console.error('SQLite load failed:', error);
    $('database-summary').textContent = 'Zählungen und Suche derzeit nicht verfügbar.';
    $('status').textContent = 'Datenbank konnte nicht geladen werden. Bitte später erneut versuchen.';
    $('entry-status').textContent = 'Belegindex nicht verfügbar.';
  });
})();
