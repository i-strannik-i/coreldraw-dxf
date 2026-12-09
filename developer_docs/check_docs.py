"""Check public documentation without Corel, network access or private fixtures."""
import ast
import json
from pathlib import Path
import re
from urllib.parse import unquote
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / 'developer_docs'


def main():
    errors = []
    files = [ROOT / 'README.md', *sorted(DOCS.rglob('*.md'))]
    for path in files:
        value = path.read_text(encoding='utf-8-sig')
        for match in re.finditer(r'!?\[[^\]]*\]\(([^)]+)\)', value):
            target = unquote(match[1].split(' "', 1)[0].strip('<>').split('#', 1)[0])
            if not target or re.match(r'[A-Za-z][A-Za-z0-9+.-]*:', target):
                continue
            if not (path.parent / target).exists():
                errors.append(f'{path.relative_to(ROOT)}: missing link {target}')
        if re.search(r'(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})', value):
            errors.append(f'{path.relative_to(ROOT)}: possible credential')
        if re.search(r'C:[/\\]+Users[/\\]+stran', value, re.I):
            errors.append(f'{path.relative_to(ROOT)}: local user path')

    for path in DOCS.rglob('*.svg'):
        ET.parse(path)
    for path in DOCS.rglob('*.json'):
        json.loads(path.read_text(encoding='utf-8'))

    module_index = (DOCS / 'MODULE_INDEX.md').read_text(encoding='utf-8')
    for folder in ('engine', 'corel_alpha', 'corel_export'):
        for path in (ROOT / folder).glob('*.py'):
            if '../' + path.relative_to(ROOT).as_posix() not in module_index:
                errors.append('Module index missing: ' + path.relative_to(ROOT).as_posix())
    test_index = (DOCS / 'TEST_INDEX.md').read_text(encoding='utf-8')
    for path in ROOT.glob('test_*.py'):
        if '../' + path.name not in test_index:
            errors.append('Test index missing module: ' + path.name)
        tree = ast.parse(path.read_text(encoding='utf-8-sig'))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith('test_'):
                if '`' + node.name + '`' not in test_index:
                    errors.append('Test index missing method: ' + node.name)

    versions = []
    for name in ('build.py', 'setup_alpha.py', 'worker.py', 'AlphaPanel.cs'):
        source = (ROOT / 'corel_alpha' / name).read_text(encoding='utf-8-sig')
        match = re.search(r'(?:VERSION|Version)\s*=\s*["\x27]([^"\x27]+)', source)
        if not match:
            errors.append('Missing version: ' + name)
        else:
            versions.append(match[1])
    channel = json.loads((ROOT / 'releases/beta.json').read_text(encoding='utf-8-sig'))
    if len(set(versions)) != 1 or channel['version'] not in versions:
        errors.append('Source versions and published channel differ; distinguish unreleased work in docs')

    report = json.loads((DOCS / 'records/verification-0.15.22.json').read_text(encoding='utf-8'))
    for case in report['cases']:
        if case['closed'] + case['open'] != case['output_contours']:
            errors.append('Invalid contour totals: ' + case['case'])
    for case in report['aspire']['cases']:
        for layer in case['layers']:
            if not all(layer[key] for key in ('active_layer_verified', 'only_layer_selected', 'focused')):
                errors.append('Incomplete historical layer review: ' + case['case'])

    forbidden = {'point', 'points', 'segments', 'source', 'target', 'saved_dxf',
                 'dxf', 'imported_dxf', 'roundtrip_dxf', 'job', 'source_ids'}

    def public_only(value):
        if isinstance(value, dict):
            if forbidden.intersection(value):
                errors.append('Private geometry/context key in public evidence')
            for item in value.values():
                public_only(item)
        elif isinstance(value, list):
            for item in value:
                public_only(item)

    for path in (DOCS / 'records').glob('*.json'):
        public_only(json.loads(path.read_text(encoding='utf-8')))
    if errors:
        raise SystemExit('\n'.join(errors))
    print(f'OK: {len(files)} Markdown files; links, indexes, JSON/SVG, versions and public evidence checked.')
    print('No Corel/Aspire invocation. Historical test results were not rerun by this checker.')


if __name__ == '__main__':
    main()
