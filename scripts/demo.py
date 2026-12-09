#!/usr/bin/env python3
"""Demonstrate both frozen Skills on an invented workbook. No model or benchmark."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import openpyxl

ROOT = Path(__file__).resolve().parents[1]

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec); sys.modules[name] = module; spec.loader.exec_module(module)
    return module

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'demo-output')
    parser.add_argument('--soffice', help='Optional path to LibreOffice for native recalculation.')
    args = parser.parse_args(); out = args.output.resolve(); out.mkdir(parents=True, exist_ok=True)
    source = out / 'input.xlsx'
    if source.exists():
        raise SystemExit('Use a new output directory; existing demo files are not overwritten.')
    book = openpyxl.Workbook(); sheet = book.active; sheet.title = 'Quarterly'
    for addr, value in {'B3': 'Units', 'C3': 'Unit price', 'D3': 'Revenue',
                         'B4': 3, 'C4': 10, 'D4': '=B4+C4',
                         'B5': 4, 'C5': 12, 'D5': '=B5*C5'}.items(): sheet[addr] = value
    book.save(source); book.close()
    repair = load('repair_tools', ROOT / 'skills/excel-formula-repair/scripts/repair_tools.py')
    review = load('review_tools', ROOT / 'skills/excel-formula-repair-v2/scripts/review_tools.py')
    patch = {'sheet': 'Quarterly', 'cell': 'D4', 'old': '=B4+C4', 'new': '=B4*C4',
             'evidence': 'Units times unit price gives revenue; headers and the unaffected D5 formula support multiplication.'}
    v1 = repair.apply_patches(source, out / 'v1-output.xlsx', [patch])
    v2_patch = dict(patch, basis='arithmetic_identity', witnesses=[{'sheet': 'Quarterly', 'cell': c} for c in ['B3', 'C3', 'D5']])
    v2 = review.apply_reviewed_patches(source, out / 'v2-output.xlsx', [v2_patch])
    assert v1['scope_passed'] and v2['scope']['scope_passed']
    rejected = review.review_patches(source, [dict(v2_patch, witnesses=[{'sheet': 'Quarterly', 'cell': 'D4'}])])
    assert not rejected['all_admitted'], 'A proposed repair cannot be its own witness.'
    results = {'synthetic_example': True, 'model_calls': 0, 'v1': v1, 'v2': v2,
               'changed_cell_witness_rejected': True, 'native_recalculation': 'not requested'}
    if args.soffice:
        with tempfile.TemporaryDirectory(prefix='excel-skill-demo-') as tmp:
            recalc = out / 'recalculated'; recalc.mkdir()
            profile = Path(tmp) / 'lo-profile'
            subprocess.run([args.soffice, f'-env:UserInstallation={profile.as_uri()}', '--headless',
                            '--convert-to', 'xlsx', '--outdir', str(recalc), str(out / 'v2-output.xlsx')], check=True, timeout=60)
            wb = openpyxl.load_workbook(recalc / 'v2-output.xlsx', data_only=True)
            assert wb['Quarterly']['D4'].value == 30 and wb['Quarterly']['D5'].value == 48
            wb.close(); results['native_recalculation'] = 'passed: D4=30, unchanged D5=48'
    (out / 'patches-v1.json').write_text(json.dumps([patch], indent=2) + '\n')
    (out / 'patches-v2.json').write_text(json.dumps([v2_patch], indent=2) + '\n')
    (out / 'verification.json').write_text(json.dumps(results, indent=2) + '\n')
    print(json.dumps(results, indent=2))

if __name__ == '__main__':
    main()
