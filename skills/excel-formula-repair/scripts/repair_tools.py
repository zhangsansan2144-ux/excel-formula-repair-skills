"""Evidence-neutral inspection and exact-scope OOXML formula patching.

No reference workbook, task identifiers, domain rules, or automatic fixes.
"""
import collections
import html
import json
from pathlib import Path
import posixpath
import re
import zipfile
import xml.etree.ElementTree as ET

import openpyxl
from openpyxl.formula.tokenizer import Tokenizer
from openpyxl.utils.cell import coordinate_to_tuple, column_index_from_string

NS = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main',
      'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}
CELL = re.compile(r'^(\$?)([A-Z]{1,3})(\$?)([1-9][0-9]*)$')


def _value(v):
    return {'kind': type(v).__name__, 'attributes': vars(v)} if hasattr(v, '__dict__') else v


def normalize(formula, origin):
    """Relative signatures without translating references out of Excel bounds."""
    row, col = coordinate_to_tuple(origin)
    def reference(text):
        prefix, sep, tail = text.rpartition('!')
        parts = []
        for address in (tail if sep else text).split(':'):
            m = CELL.fullmatch(address)
            if not m:
                return text
            ca, c, ra, rr = m.groups()
            cc, rr = column_index_from_string(c), int(rr)
            parts.append(f'C${cc}' if ca else f'C[{cc-col}]')
            parts[-1] += f'R${rr}' if ra else f'R[{rr-row}]'
        return (prefix + '!' if sep else '') + ':'.join(parts)
    try:
        return ''.join(reference(t.value) if t.type == 'OPERAND' and t.subtype == 'RANGE' else t.value
                       for t in Tokenizer(formula).items if t.type != 'WHITE-SPACE')
    except Exception:
        return formula


def inspect_book(path, limit=24):
    w = openpyxl.load_workbook(path, data_only=False)
    cached = openpyxl.load_workbook(path, data_only=True, read_only=True)
    inventory, candidates, seen = [], [], set()
    def flag(sheet, cell, reason, priority):
        key = (sheet, cell.coordinate, reason)
        if key not in seen:
            seen.add(key)
            candidates.append({'sheet': sheet, 'cell': cell.coordinate, 'value': _value(cell.value),
                               'reason': reason, 'priority': priority})
    for sheet in w:
        formulas, row_groups, col_groups = [], collections.defaultdict(list), collections.defaultdict(list)
        for row in sheet.iter_rows():
            for c in row:
                if c.data_type == 'f' and isinstance(c.value, str):
                    formulas.append(c)
                    sig = normalize(c.value, c.coordinate)
                    row_groups[c.row].append((c, sig))
                    col_groups[c.column].append((c, sig))
                    if '#REF!' in c.value:
                        flag(sheet.title, c, 'Broken reference in formula', 100)
                elif c.data_type == 'e':
                    flag(sheet.title, c, 'Stored Excel error; trace its cause', 80)
        for groups, axis in [(row_groups, 'row'), (col_groups, 'column')]:
            for group in groups.values():
                counts = collections.Counter(sig for _, sig in group)
                common, n = counts.most_common(1)[0]
                if n >= 3 and n / len(group) >= .6:
                    for c, sig in group:
                        if sig != common and counts[sig] == 1:
                            flag(sheet.title, c, f'Unique {axis} formula pattern; inspect boundaries and labels before deciding', 40)
        errors = [{'cell': c.coordinate, 'value': c.value} for row in cached[sheet.title].iter_rows() for c in row if c.data_type == 'e']
        inventory.append({'sheet': sheet.title, 'rows': sheet.max_row, 'columns': sheet.max_column,
                          'ordinary_formulas': len(formulas), 'cached_error_count': len(errors),
                          'cached_error_examples': errors[:4]})
    w.close()
    cached.close()
    candidates.sort(key=lambda x: -x['priority'])
    return {'sheets': inventory, 'candidate_count': len(candidates), 'candidates': candidates[:limit],
            'note': 'Heuristic candidates only. Missing flags do not imply correctness. Inspect evidence before editing.'}


def _sheet_parts(z):
    workbook = ET.fromstring(z.read('xl/workbook.xml'))
    rels = ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
    targets = {x.attrib['Id']: x.attrib['Target'] for x in rels}
    return {x.attrib['name']: posixpath.normpath(targets[x.attrib['{' + NS['r'] + '}id']].lstrip('/'))
            if targets[x.attrib['{' + NS['r'] + '}id']].startswith('/')
            else posixpath.normpath(posixpath.join('xl', targets[x.attrib['{' + NS['r'] + '}id']]))
            for x in workbook.find('m:sheets', NS)}


def _render_cell(raw, address, formula):
    expr = rb'<c\b[^>]*\br="' + address.encode() + rb'"[^>]*?(?:/>|>.*?</c>)'
    matches = list(re.finditer(expr, raw, re.S))
    if len(matches) != 1:
        raise ValueError(f'{address}: expected one existing unprefixed cell; inserting new cells is unsupported')
    m = matches[0]
    cell = m.group()
    oldf = re.search(rb'<f\b([^>]*?)(?:/>|>.*?</f>)', cell, re.S)
    if oldf and re.search(rb'\bt\s*=', oldf.group(1)):
        raise ValueError(f'{address}: shared/array/data-table formulas require a native-aware workflow')
    start = re.match(rb'<c\b[^>]*>', cell).group()
    start = re.sub(rb'\s+t="[^"]*"', b'', start)
    start = start[:-2] + b'>' if start.endswith(b'/>') else start
    body = b'' if cell.endswith(b'/>') else cell[cell.index(b'>')+1:-4]
    body = re.sub(rb'<(?:f|v|is)\b[^>]*?(?:/>|>.*?</(?:f|v|is)>)', b'', body, flags=re.S)
    new = start + b'<f>' + html.escape(formula[1:], quote=False).encode() + b'</f>' + body + b'</c>'
    return raw[:m.start()] + new + raw[m.end():]


def _replacement_parts(source, patches):
    w = openpyxl.load_workbook(source, data_only=False)
    seen, replacements = set(), {}
    try:
        with zipfile.ZipFile(source) as z:
            parts = _sheet_parts(z)
            for p in patches:
                if not all(k in p for k in ['sheet', 'cell', 'old', 'new', 'evidence']):
                    raise ValueError('Patch requires sheet, cell, old, new and evidence')
                sheet, cell, formula = p['sheet'], p['cell'], p['new']
                if not re.fullmatch(r'[A-Z]{1,3}[1-9][0-9]*', cell) or (sheet, cell) in seen:
                    raise ValueError('Invalid or duplicate patch coordinate')
                if not isinstance(formula, str) or not formula.startswith('=') or not formula[1:].strip() or not str(p['evidence']).strip():
                    raise ValueError('Expected a formula and nonempty evidence')
                old = w[sheet][cell]
                if not isinstance(old.value, (str, int, float, type(None), bool)) or old.value != p['old']:
                    raise ValueError(f'{sheet}!{cell}: expected old value does not match, or special formula is unsupported')
                part = parts[sheet]
                replacements[part] = _render_cell(replacements.get(part, z.read(part)), cell, formula)
                seen.add((sheet, cell))
    finally:
        w.close()
    return replacements


def apply_patches(source, destination, patches):
    if Path(source).resolve() == Path(destination).resolve():
        raise ValueError('Keep the input immutable; write to a separate file')
    replacements = _replacement_parts(source, patches)
    with zipfile.ZipFile(source) as z, zipfile.ZipFile(destination, 'w') as out:
        for item in z.infolist():
            out.writestr(item, replacements.get(item.filename, z.read(item.filename)))
    return verify_patch_scope(source, destination, patches)


def verify_patch_scope(source, destination, patches):
    expected = _replacement_parts(source, patches)
    with zipfile.ZipFile(source) as a, zipfile.ZipFile(destination) as b:
        if a.namelist() != b.namelist():
            raise ValueError('Package entries or ordering changed')
        bad = [n for n in a.namelist() if b.read(n) != expected.get(n, a.read(n))]
        if bad:
            raise ValueError('Undeclared package changes: ' + ', '.join(bad[:8]))
    return {'scope_passed': True, 'patch_count': len(patches), 'changed_worksheet_parts': sorted(expected),
            'semantic_correctness': 'not established by this check'}


def check_recalculated(source, recalculated, patches):
    def errors(path):
        w = openpyxl.load_workbook(path, data_only=True, read_only=True)
        result = {(s.title, c.coordinate, c.value) for s in w for row in s.iter_rows() for c in row if c.data_type == 'e'}
        w.close()
        return result
    prior, after = errors(source), errors(recalculated)
    w = openpyxl.load_workbook(recalculated, data_only=True, read_only=True)
    values = [{'sheet': p['sheet'], 'cell': p['cell'], 'cached_value': w[p['sheet']][p['cell']].value} for p in patches]
    w.close()
    return {'prior_error_count': len(prior), 'after_error_count': len(after),
            'new_errors': sorted(after - prior)[:30], 'resolved_error_count': len(prior - after),
            'patched_values': values, 'semantic_correctness': 'requires independent task-specific checks'}
