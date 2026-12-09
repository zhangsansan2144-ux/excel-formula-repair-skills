#!/usr/bin/env python3
"""Copy one frozen Skill into a user-selected agent Skill directory."""
import argparse
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--version', choices=['v1', 'v2'], required=True)
p.add_argument('--destination', type=Path, required=True, help='Parent Skill directory configured by your agent.')
a = p.parse_args()
name = 'excel-formula-repair' + ('-v2' if a.version == 'v2' else '')
target = a.destination.expanduser() / name
if target.exists(): raise SystemExit(f'Refusing to overwrite existing Skill: {target}')
shutil.copytree(ROOT / 'skills' / name, target, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
print(f'Installed {name} to {target}. Configure your agent to load this Skill explicitly.')
