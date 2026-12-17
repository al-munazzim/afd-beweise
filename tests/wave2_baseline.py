"""Frozen OCR metadata immediately before adjudication wave 2; historical tests only."""

WAVE2_BASELINE = {
    'page-079-ref-23-01': {'status': 'citation_checked', 'review_note': 'Am Seitenbild geprüfte Belegzeile; kein freigegebener vollständiger Zitatblock. Originalquelle nicht unabhängig geprüft.', 'reviewed_on': '2026-12-15'},
    'page-231-ref-62-02': {'status': 'citation_checked', 'review_note': 'Am Seitenbild geprüfte Belegzeile; kein eigenständiges Zitat freigegeben.', 'reviewed_on': '2026-12-16'},
    'page-353-ref-84-01': {'status': 'needs_adjudication', 'review_note': 'Am Seitenbild geprüft; Zuordnung, Zitatgrenze oder Quellenmetadaten bleiben in kuratierter Prüfung. Originalquelle nicht unabhängig geprüft.', 'reviewed_on': '2026-12-16'},
    'page-354-ref-394-01': {'status': 'needs_adjudication', 'review_note': 'Am Seitenbild geprüft; Zuordnung, Zitatgrenze oder Quellenmetadaten bleiben in kuratierter Prüfung. Originalquelle nicht unabhängig geprüft.', 'reviewed_on': '2026-12-16'},
    'page-449-ref-486-05': {'status': 'needs_adjudication', 'review_note': 'Am Seitenbild geprüft; Zuordnung oder Freigabe offen.', 'reviewed_on': '2026-12-16'},
    'page-157-ref-99-02': {'status': 'needs_adjudication', 'review_note': 'Am Seitenbild geprüft; Zuordnung oder Freigabe offen.', 'reviewed_on': '2026-12-16'},
    'page-313-ref-79-02': {'status': 'needs_adjudication', 'review_note': 'Am Seitenbild geprüft; Zuordnung, Zitatgrenze oder Quellenmetadaten bleiben in kuratierter Prüfung. Originalquelle nicht unabhängig geprüft.', 'reviewed_on': '2026-12-16'},
    'page-353-ref-260-02': {'status': 'needs_adjudication', 'review_note': 'Am Seitenbild geprüft; Zuordnung, Zitatgrenze oder Quellenmetadaten bleiben in kuratierter Prüfung. Originalquelle nicht unabhängig geprüft.', 'reviewed_on': '2026-12-16'},
}


def before_wave2(candidate):
    return {**candidate, **WAVE2_BASELINE.get(candidate['id'], {})}
