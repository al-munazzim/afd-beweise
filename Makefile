PYTHON := .venv/bin/python
WORK ?= local
COUNT ?= 50
BATCH_ID ?= ocr-pilot-001
BUNDLE := $(WORK)/PdfDocumentCard-Do1H81TL.js
BUNDLE_URL := https://can-puvg-dfssae-ddlrt.lovable.app/assets/PdfDocumentCard-Do1H81TL.js
TESSDATA := $(WORK)/tessdata

.PHONY: deps bundle tessdata download manifest pdf ocr candidates index-candidates database test serve all

all: manifest pdf ocr candidates database

.venv/bin/python:
	uv venv .venv
	uv pip install --python $(PYTHON) -r requirements.txt

deps: .venv/bin/python

$(BUNDLE):
	mkdir -p "$(WORK)"
	curl -fsSL --retry 3 "$(BUNDLE_URL)" -o "$@.part"
	printf '%s  %s\n' 'e5f475a9bc42f9bcd331cc4ba0c03b70d9aaac6dca90d80b59610c59b138808c' "$@.part" | sha256sum -c -
	mv "$@.part" "$@"

bundle: $(BUNDLE)

$(TESSDATA)/deu.traineddata:
	mkdir -p "$(TESSDATA)"
	curl -fsSL --retry 3 https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/deu.traineddata -o "$@.part"
	printf '%s  %s\n' '19d219bbb6672c869d20a9636c6816a81eb9a71796cb93ebe0cb1530e2cdb22d' "$@.part" | sha256sum -c -
	mv "$@.part" "$@"

$(TESSDATA)/eng.traineddata:
	mkdir -p "$(TESSDATA)"
	curl -fsSL --retry 3 https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/eng.traineddata -o "$@.part"
	printf '%s  %s\n' '7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2' "$@.part" | sha256sum -c -
	mv "$@.part" "$@"

tessdata: $(TESSDATA)/deu.traineddata $(TESSDATA)/eng.traineddata

download: deps bundle
	$(PYTHON) scripts/download_report.py --bundle "$(BUNDLE)" --output-dir "$(WORK)" --download-only

manifest: download
	$(PYTHON) scripts/build_manifest.py --bundle "$(BUNDLE)" --images "$(WORK)/pages" --output data/pages.json

pdf: download
	$(PYTHON) scripts/download_report.py --bundle "$(BUNDLE)" --output-dir "$(WORK)" --pdf-only

ocr: download tessdata
	tesseract --version
	$(PYTHON) scripts/ocr_report.py --images "$(WORK)/pages" --output "$(WORK)/ocr" --tessdata "$(TESSDATA)"

# Full OCR stays local; explicitly selected unverified anchors are public with status labels.
candidates: deps
	$(PYTHON) scripts/extract_candidates.py --manifest data/pages.json --ocr-pages "$(WORK)/ocr/pages" --output local/candidates.jsonl

index-candidates: deps
	$(PYTHON) scripts/index_ocr_candidates.py --count $(COUNT) --batch-id $(BATCH_ID)

database: deps
	$(PYTHON) scripts/build_database.py --manifest data/pages.json --evidence data/evidence.json --candidates data/ocr_candidates.json --inventory data/ocr_inventory.json --page-reviews data/page_reviews.json --page-scans data/page_scans.json --page-scan-audit data/page_scan_pilot_20261217_audit.json --page-single-reads data/page_single_read_sightings.json --page-discovery-audit data/page_discovery_242a_quote_audit.json --output data/afd.sqlite

test: deps
	$(PYTHON) -m unittest discover -s tests -v
	$(PYTHON) -m json.tool data/pages.json >/dev/null
	$(PYTHON) -m json.tool data/evidence.json >/dev/null
	$(PYTHON) -m json.tool data/ocr_candidates.json >/dev/null
	$(PYTHON) -m json.tool data/ocr_inventory.json >/dev/null
	$(PYTHON) -m json.tool data/page_reviews.json >/dev/null
	$(PYTHON) -m json.tool data/page_scans.json >/dev/null
	$(PYTHON) -m json.tool data/page_single_read_sightings.json >/dev/null
	$(PYTHON) -m json.tool data/page_scan_pilot_20261217_audit.json >/dev/null
	$(PYTHON) -m json.tool data/page_discovery_242a_quote_audit.json >/dev/null

serve:
	python3 -m http.server 8768 --bind 127.0.0.1
