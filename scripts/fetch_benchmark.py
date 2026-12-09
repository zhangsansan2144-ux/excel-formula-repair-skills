#!/usr/bin/env python3
"""Acquire the pinned benchmark, verify its hash and export the fixed task metadata."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
URL = 'https://huggingface.co/datasets/KAKA22/SpreadsheetBench-v2/resolve/main/spreadsheetbench-v2-verified.zip'
SHA = '217f73179be93137f0c56e33c926e2ac9501398b6db506d2f14c017912d06d1c'
COMMIT = '3f71185636520f659f1edf303bd1b4d5451bb46b'
PREFIX = 'spreadsheetbench-v2-verified/Debugging/'

def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda: f.read(1024 * 1024), b''): h.update(b)
    return h.hexdigest()

def download(url, destination, expected):
    if destination.exists():
        if sha(destination) != expected: raise ValueError(f'Existing file has unexpected hash: {destination}')
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp = destination.with_suffix(destination.suffix + '.partial')
    if temp.exists(): raise ValueError(f'Remove or inspect the incomplete download first: {temp}')
    try:
        with urllib.request.urlopen(url, timeout=120) as r, temp.open('xb') as f: shutil.copyfileobj(r, f)
        if sha(temp) != expected: raise ValueError('Download hash differs from the frozen experiment')
        temp.rename(destination)
    except BaseException:
        if temp.exists(): temp.unlink()
        raise

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--archive', type=Path, help='Use an existing Verified ZIP instead of downloading.')
    p.add_argument('--download', action='store_true', help='Download the ~97 MiB benchmark archive.')
    p.add_argument('--upstream', action='store_true', help='Download hash-verified evaluator source from the fixed commit.')
    p.add_argument('--extract-inputs', action='store_true', help='Export the 20 corrupted workbooks to task-local input folders.')
    p.add_argument('--include-references', action='store_true', help='Export references to evaluator-only folders; never expose them to an agent.')
    p.add_argument('--output', type=Path, default=ROOT / 'data')
    a = p.parse_args(); out = a.output.resolve(); out.mkdir(parents=True, exist_ok=True)
    archive = a.archive or out / 'verified.zip'
    if a.archive and a.download: p.error('Use either --archive or --download.')
    if a.download: download(URL, archive, SHA)
    if not archive.exists(): p.error('Provide --archive PATH or --download.')
    if sha(archive) != SHA: raise ValueError('Dataset hash mismatch; refusing to change the evaluation version')
    tasks = json.loads((ROOT / 'evaluation/tasks.json').read_text())['tasks']
    selected = {x['id'] for x in tasks}
    with zipfile.ZipFile(archive) as z:
        rows = [r for r in json.loads(z.read(PREFIX + 'dataset.json')) if r['id'] in selected]
        if {r['id'] for r in rows} != selected: raise ValueError('Task IDs missing from the archive')
        (out / 'selected-task-metadata.json').write_text(json.dumps(rows, indent=2) + '\n')
        for row in rows:
            for enabled, key, folder in [(a.extract_inputs, 'spreadsheet_path', 'inputs'),
                                          (a.include_references, 'golden_response_path', 'references')]:
                if enabled:
                    target = out / folder / row['id'] / ('input.xlsx' if folder == 'inputs' else 'reference.xlsx')
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if target.exists(): raise FileExistsError(target)
                    target.write_bytes(z.read(PREFIX + row[key]))
    if a.upstream:
        manifest = json.loads((ROOT / 'evaluation/manifest.json').read_text())
        for original, expected in manifest['upstream_sha256'].items():
            relative = original.removeprefix('local-validation/upstream/')
            if relative == original or '..' in Path(relative).parts: raise ValueError('Unexpected upstream path')
            download(f'https://raw.githubusercontent.com/RUCKBReasoning/SpreadsheetBench-2/{COMMIT}/{relative}',
                     out / 'upstream' / relative, expected)
    print(json.dumps({'dataset_sha256_verified': True, 'selected_tasks': len(rows),
                      'upstream_commit': COMMIT, 'inference_calls': 0, 'regrading': False}, indent=2))

if __name__ == '__main__': main()
