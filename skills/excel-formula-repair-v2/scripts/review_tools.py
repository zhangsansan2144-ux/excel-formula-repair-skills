"""Workbook-only evidence checks and anchor hypotheses; never a semantic oracle."""
from collections import Counter, defaultdict
import re

import openpyxl
from openpyxl.formula.tokenizer import Tokenizer
from openpyxl.formula.translate import Translator

from repair_tools import apply_patches, normalize, _value, CELL

BASES = {'broken_reference', 'parallel_formula', 'period_or_label',
         'arithmetic_identity', 'copy_semantics'}
ADDRESS = re.compile(r'^[A-Z]{1,3}[1-9][0-9]*$')


def _without_anchors(formula):
    # Remove locks only from reference tokens; preserve quoted text such as "$A$1".
    def strip_reference(value):
        prefix, sep, tail = value.rpartition('!')
        addresses = (tail if sep else value).split(':')
        if not all(CELL.fullmatch(x) for x in addresses):
            return value
        return (prefix + '!' if sep else '') + ':'.join(x.replace('$', '') for x in addresses)
    return '=' + ''.join(strip_reference(t.value) if t.type == 'OPERAND' and t.subtype == 'RANGE'
                         else t.value for t in Tokenizer(formula).items)


def copy_probe(formula, origin, targets):
    """Translate a formula without guessing the intended anchor policy."""
    result = []
    for target in targets:
        try:
            result.append({'target': target, 'formula': Translator(formula, origin=origin).translate_formula(target)})
        except Exception as exc:
            result.append({'target': target, 'unsupported': str(exc)})
    return {'origin': origin, 'formula': formula, 'copies': result,
            'note': 'Compare these translations with independent peers and labels; no automatic correctness verdict.'}


def audit_anchors(path, limit=16):
    """Find differing locks among geometrically parallel A1 formulas.

    Only hypotheses: a fixed shared assumption can legitimately differ from peers.
    A uniformly wrong pattern need not be detected. No values or answer files used.
    """
    w = openpyxl.load_workbook(path, data_only=False)
    flags, seen = [], set()
    try:
        for sheet in w:
            groups = defaultdict(list)
            for row in sheet.iter_rows():
                for c in row:
                    if c.data_type != 'f' or not isinstance(c.value, str):
                        continue
                    try:
                        geometry = normalize(_without_anchors(c.value), c.coordinate)
                        signature = normalize(c.value, c.coordinate)
                    except Exception:
                        continue
                    for axis, position in [('row', c.row), ('column', c.column)]:
                        groups[(axis, position, geometry)].append((c, signature))
            for (axis, _, _), group in groups.items():
                counts = Counter(sig for _, sig in group)
                if len(group) < 2 or len(counts) < 2:
                    continue
                common, support = counts.most_common(1)[0]
                tied = sum(n == support for n in counts.values()) > 1
                for c, sig in group:
                    if not tied and sig == common:
                        continue
                    key = (sheet.title, c.coordinate, axis)
                    if key in seen:
                        continue
                    seen.add(key)
                    peers = [p for p, psig in group if p.coordinate != c.coordinate and psig != sig]
                    peers.sort(key=lambda p: abs(p.row-c.row)+abs(p.column-c.column))
                    flags.append({'sheet': sheet.title, 'cell': c.coordinate, 'formula': c.value,
                                  'axis': axis, 'peer_count': len(peers),
                                  'peers': [{'cell': p.coordinate, 'formula': p.value} for p in peers[:3]],
                                  'reason': 'Same relative reference geometry, different row/column locks; inspect labels and copy intent.'})
    finally:
        w.close()
    flags.sort(key=lambda p: -p['peer_count'])
    return {'candidate_count': len(flags), 'candidates': flags[:limit],
            'note': 'Hypotheses only; not an exhaustive anchor validator or automatic patch list.'}


def review_patches(source, patches):
    """Reject unsupported evidence classes and missing/changed-only witnesses.

    Witness values come from the original workbook. The caller must still judge
    whether they support the stated contradiction; metadata cannot prove intent.
    """
    w = openpyxl.load_workbook(source, data_only=False)
    changing = {(p.get('sheet'), p.get('cell')) for p in patches}
    seen, decisions = set(), []
    try:
        for p in patches:
            errors, witnesses = [], []
            key = (p.get('sheet'), p.get('cell'))
            valid_cell = key[0] in w.sheetnames and isinstance(key[1], str) and ADDRESS.fullmatch(key[1])
            if not valid_cell:
                errors.append('Invalid patch cell')
            elif _value(w[key[0]][key[1]].value) != p.get('old'):
                errors.append('Old value does not match original input')
            if key in seen:
                errors.append('Duplicate patch cell')
            seen.add(key)
            if p.get('basis') not in BASES:
                errors.append('No supported current-workbook evidence basis')
            if not isinstance(p.get('evidence'), str) or not p['evidence'].strip():
                errors.append('Missing explanation of original contradiction')
            if not isinstance(p.get('new'), str) or not p['new'].startswith('=') or not p['new'][1:].strip():
                errors.append('Replacement must be a nonempty formula')
            if p.get('old') == p.get('new'):
                errors.append('No-op patch')
            refs = p.get('witnesses', [])
            if not isinstance(refs, list):
                refs = []
                errors.append('Witnesses must be a list')
            distinct = set()
            for ref in refs:
                if not isinstance(ref, dict):
                    errors.append('Invalid witness'); continue
                sh, cell = ref.get('sheet'), ref.get('cell')
                if sh not in w.sheetnames or not isinstance(cell, str) or not ADDRESS.fullmatch(cell):
                    errors.append('Invalid witness cell'); continue
                if (sh, cell) in changing:
                    errors.append('Witness is inside proposed patch set'); continue
                value = w[sh][cell].value
                if value is None or value == '':
                    errors.append('Witness is empty'); continue
                if (sh, cell) not in distinct:
                    distinct.add((sh, cell))
                    witnesses.append({'sheet': sh, 'cell': cell, 'original_value': _value(value)})
            if len(distinct) < (1 if p.get('basis') == 'broken_reference' else 2):
                errors.append('Insufficient distinct, unchanged witnesses')
            decisions.append({'sheet': key[0], 'cell': key[1], 'admitted': not errors,
                              'basis': p.get('basis'), 'problems': errors, 'witnesses': witnesses})
    finally:
        w.close()
    return {'all_admitted': all(d['admitted'] for d in decisions), 'patch_count': len(patches),
            'decisions': decisions,
            'semantic_correctness': 'not proven; witness relevance and necessity require independent judgment'}


def apply_reviewed_patches(source, destination, patches):
    review = review_patches(source, patches)
    if not review['all_admitted']:
        failures = [(d['sheet'], d['cell'], d['problems']) for d in review['decisions'] if not d['admitted']]
        raise ValueError('Patch admission failed: ' + str(failures[:8]))
    return {'admission': review, 'scope': apply_patches(source, destination, patches)}
