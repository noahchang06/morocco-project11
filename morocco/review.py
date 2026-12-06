"""Build offline evidence collection or prediction-free reviewer packets."""

import argparse
import json
from pathlib import Path
from .study import read_jsonl
from .evidence import prepare


def build(processed, output, records=None, as_of_date=None, outdated_years=2):
    pages = read_jsonl(Path(processed) / 'pages.jsonl')
    if records is not None:
        dates = {r.get('as_of_date') for r in records if r.get('as_of_date')}
        if len(dates) > 1:
            raise ValueError('Reviewer records contain inconsistent evidence cutoffs')
        cutoff = as_of_date or next(iter(dates), None)
        data = prepare(records, pages, cutoff, outdated_years)
        mode = 'labels'
    else:
        rows = read_jsonl(Path(processed) / 'inventory.jsonl')
        data = [
            {'title': r['path'], 'pages': [p for p in pages if p['document_id'] == r['document_id']]}
            for r in rows
            if 'document_id' in r
        ]
        mode = 'evidence'
    payload = (
        json.dumps(data, ensure_ascii=True).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    )
    Path(output).write_text(HTML.replace('__MODE__', json.dumps(mode)).replace('__DATA__', payload), encoding='utf-8')


# The page is kept in its own file so that its markup and script can be read,
# formatted and reviewed as HTML. build() fills in __MODE__ and __DATA__.
HTML = Path(__file__).with_name('review_template.html').read_text(encoding='utf-8')

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--processed', default='data/processed')
    p.add_argument('--records')
    p.add_argument('--output', required=True)
    p.add_argument('--as-of-date')
    p.add_argument('--outdated-years', type=int, default=2)
    a = p.parse_args()
    build(a.processed, a.output, read_jsonl(a.records) if a.records else None, a.as_of_date, a.outdated_years)
