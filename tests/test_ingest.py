import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from morocco.ingest import chunks, ingest


class IngestionTests(unittest.TestCase):
    def test_offsets_and_coverage(self):
        text = 'Policy المغرب stratégie ' * 30
        spans = list(chunks(text, 80, 10))
        self.assertEqual(spans[-1][1], len(text))
        for start, end, value in spans:
            self.assertEqual(value, text[start:end])
        self.assertEqual(set(range(len(text))), {i for start, end, _ in spans for i in range(start, end)})

    def test_duplicates_and_reproducibility(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'raw'
            source.mkdir()
            for name in ['a.txt', 'copy.txt']:
                (source / name).write_text('Synthetic test evidence.', encoding='utf-8')
            report = ingest(source, root / 'out')
            self.assertEqual(report['duplicates'], 1)
            self.assertEqual(report['unique_documents'], 1)
            self.assertEqual(report, ingest(source, root / 'out'))

    def test_pages_never_cross_and_empty_pages_flagged(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'raw'
            source.mkdir()
            (source / 'test.pdf').write_bytes(b'synthetic fixture')
            with patch('morocco.ingest.read_pages', return_value=['Page one.', '', 'Page three.']):
                report = ingest(source, root / 'out')
            self.assertEqual(report['needs_review'], 1)
            rows = [json.loads(line) for line in (root / 'out/chunks.jsonl').read_text().splitlines()]
            self.assertEqual([r['page'] for r in rows], [1, 3])

    def test_pdf_extractor_is_explicit_and_recorded(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'raw'
            source.mkdir()
            (source / 'test.pdf').write_bytes(b'synthetic fixture')
            with patch('morocco.ingest.read_pages', return_value=['Page one.']) as reader:
                default = ingest(source, root / 'default')
                chosen = ingest(source, root / 'chosen', extractor='pymupdf')
            # The default never depends on which PDF libraries are installed.
            self.assertEqual([call.args[1] for call in reader.call_args_list], ['pypdf', 'pymupdf'])
            self.assertEqual(default['pdf_extractor'], 'pypdf')
            self.assertEqual(chosen['pdf_extractor'], 'pymupdf')
            self.assertEqual(json.loads((root / 'chosen/report.json').read_text())['pdf_extractor'], 'pymupdf')
            with self.assertRaises(ValueError):
                ingest(source, root / 'unknown', extractor='other')

    def test_default_pdf_extraction_does_not_import_pymupdf(self):
        from unittest.mock import MagicMock
        from morocco.ingest import read_pages

        try:
            import pypdf  # noqa: F401
        except ImportError:
            self.skipTest('pypdf is not installed')
        page = MagicMock()
        page.extract_text.return_value = 'pypdf text'
        # None in sys.modules makes any "import pymupdf" fail, as if it were absent.
        with (
            patch.dict('sys.modules', {'pymupdf': None}),
            patch('pypdf.PdfReader', return_value=MagicMock(pages=[page])),
        ):
            self.assertEqual(read_pages(Path('any.pdf')), ['pypdf text'])
            with self.assertRaises(RuntimeError):
                read_pages(Path('any.pdf'), 'pymupdf')
        with self.assertRaises(ValueError):
            read_pages(Path('notes.txt'), 'other')

    def test_output_cannot_contaminate_source(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                ingest(directory, Path(directory) / 'generated')


if __name__ == '__main__':
    unittest.main()
