/* Static SQLite/WASM viewer. The public DB contains reviewed entries only. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  let db = null;
  let totalPages = 0;
  let offset = 0;
  const batch = 24;
  const sourcePattern = /^https:\/\/can-puvg-dfssae-ddlrt\.lovable\.app\/__l5e\/assets-v1\/[a-f0-9-]+\/page-\d{3}\.webp$/;

  function query(sql, params = []) {
    const statement = db.prepare(sql);
    try {
      statement.bind(params);
      const rows = [];
      while (statement.step()) rows.push(statement.getAsObject());
      return rows;
    } finally { statement.free(); }
  }

  function sourceLink(row) {
    return row && sourcePattern.test(row.url) ? row.url : null;
  }

  function renderPages() {
    const rows = query('SELECT page, source_url AS url, sha256 FROM pages ORDER BY page LIMIT ? OFFSET ?', [batch, offset]);
    const list = $('pages');
    list.replaceChildren();
    for (const row of rows) {
      const url = sourceLink(row);
      if (!url) continue;
      const li = document.createElement('li');
      const a = document.createElement('a');
      a.textContent = `Seite ${row.page}`;
      a.href = url;
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      li.append(a);
      const small = document.createElement('small');
      small.textContent = `SHA-256: ${row.sha256.slice(0, 16)}…`;
      li.append(small);
      list.append(li);
    }
    $('status').textContent = `${totalPages} Seiten in SQLite · Anzeige ${offset + 1}–${Math.min(offset + batch, totalPages)}`;
    $('prev').disabled = offset === 0;
    $('next').disabled = offset + batch >= totalPages;
  }

  function renderEntries() {
    const needle = $('search').value.trim().slice(0, 100);
    const rows = query(`SELECT e.id, e.source_type, e.quote, e.claim_in_filing,
      e.editorial_assessment, e.primary_source_url, e.reviewer, e.notes,
      COALESCE((SELECT group_concat(name, ', ') FROM evidence_people WHERE evidence_id=e.id), '') AS people,
      COALESCE((SELECT group_concat(name, ', ') FROM evidence_organizations WHERE evidence_id=e.id), '') AS organizations
      FROM evidence e WHERE ? = '' OR instr(lower(e.quote), lower(?)) > 0
      OR instr(lower(e.claim_in_filing), lower(?)) > 0
      OR EXISTS(SELECT 1 FROM evidence_people p WHERE p.evidence_id=e.id AND instr(lower(p.name), lower(?)) > 0)
      OR EXISTS(SELECT 1 FROM evidence_organizations o WHERE o.evidence_id=e.id AND instr(lower(o.name), lower(?)) > 0)
      ORDER BY e.id LIMIT 100`, [needle, needle, needle, needle, needle]);
    $('entries').replaceChildren();
    for (const row of rows) {
      const li = document.createElement('li');
      const title = document.createElement('strong');
      title.textContent = row.people || row.organizations || row.source_type;
      li.append(title);
      const quote = document.createElement('p');
      quote.textContent = `Zitat laut Schriftsatz: „${row.quote}“`;
      li.append(quote);
      const claim = document.createElement('p');
      claim.textContent = `Einordnung im Schriftsatz: ${row.claim_in_filing}`;
      li.append(claim);
      if (row.editorial_assessment) {
        const assessment = document.createElement('p');
        assessment.textContent = `Eigene Einordnung: ${row.editorial_assessment}`;
        li.append(assessment);
      }
      if (row.notes) {
        const notes = document.createElement('p');
        notes.className = 'muted';
        notes.textContent = `Prüfhinweis: ${row.notes}`;
        li.append(notes);
      }
      for (const {page, url} of query('SELECT p.page, p.source_url AS url FROM evidence_pages ep JOIN pages p ON p.page=ep.page WHERE ep.evidence_id=? ORDER BY p.page', [row.id])) {
        if (!sourceLink({url})) continue;
        const a = document.createElement('a');
        a.textContent = `Schriftsatz: Seite ${page}`;
        a.href = url;
        a.target = '_blank';
        a.rel = 'noopener noreferrer';
        li.append(a, document.createTextNode(' '));
      }
      if (row.primary_source_url && /^https:\/\//.test(row.primary_source_url)) {
        const a = document.createElement('a');
        a.textContent = 'Primärquelle';
        a.href = row.primary_source_url;
        a.target = '_blank';
        a.rel = 'noopener noreferrer';
        li.append(a);
      }
      $('entries').append(li);
    }
    $('entry-status').textContent = rows.length ? `${rows.length} am Seitenbild geprüfte Fundstellen${rows.length === 100 ? ' (max. 100 angezeigt)' : ''}.` : 'Keine Fundstellen zu dieser Suche.';
  }

  $('prev').addEventListener('click', () => { offset = Math.max(0, offset - batch); renderPages(); });
  $('next').addEventListener('click', () => { offset += batch; renderPages(); });
  $('open').addEventListener('click', () => {
    const number = Number($('page').value);
    if (!Number.isInteger(number) || number < 1 || number > totalPages || !db) {
      $('status').textContent = 'Bitte eine gültige Seitenzahl von 1 bis 682 eingeben.';
      return;
    }
    const [row] = query('SELECT source_url AS url FROM pages WHERE page=?', [number]);
    const url = sourceLink(row);
    if (url) window.open(url, '_blank', 'noopener,noreferrer');
  });
  $('search').addEventListener('input', () => { if (db) renderEntries(); });

  Promise.all([
    initSqlJs({locateFile: filename => `vendor/sql.js/${filename}`}),
    fetch('data/afd.sqlite').then(response => { if (!response.ok) throw Error('SQLite nicht verfügbar'); return response.arrayBuffer(); })
  ]).then(([SQL, bytes]) => {
    db = new SQL.Database(new Uint8Array(bytes));
    totalPages = query('SELECT COUNT(*) AS n FROM pages')[0].n;
    if (totalPages !== 682 || query('PRAGMA integrity_check')[0].integrity_check !== 'ok') throw Error('Ungültige Datenbank');
    renderPages();
    renderEntries();
  }).catch(error => {
    console.error('SQLite load failed:', error);
    $('status').textContent = 'Datenbank konnte nicht geladen werden. Bitte später erneut versuchen.';
    $('entry-status').textContent = 'Belegindex nicht verfügbar.';
  });
})();
