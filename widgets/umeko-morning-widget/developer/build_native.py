"""Freeze the native helper on its target platform. Never uses a dev launcher."""
import argparse
from pathlib import Path
import platform
import subprocess
import sys


def target():
    name = {'Darwin': 'macos', 'Linux': 'linux', 'Windows': 'windows'}.get(platform.system())
    cpu = {'amd64': 'x64', 'x86_64': 'x64', 'arm64': 'arm64', 'aarch64': 'arm64'}.get(platform.machine().lower())
    if not name or not cpu:
        raise ValueError('Unsupported host for native freeze')
    return f'{name}-{cpu}'


def main():
    p = argparse.ArgumentParser()
    p.add_argument('work', type=Path)
    p.add_argument('--target')
    args = p.parse_args()
    here = Path(__file__).resolve().parent
    work = args.work.resolve()
    native = target()
    if args.target and args.target != native:
        p.error(f'{args.target} must be built on its own platform; current: {native}')
    extra = ['--windowed'] if native.startswith('windows-') else []
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onefile',
                    '--additional-hooks-dir', str(here/'hooks'), '--name','morning-reader', '--distpath', str(work/'dist'), '--workpath', str(work/'work'),
                    '--specpath', str(work/'spec'), *extra, str(here/'native_entry.py')], check=True)
    bundle = work / 'dist' / ('morning-reader.exe' if native.startswith('windows-') else 'morning-reader')
    print(f'Built {native}: {bundle}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
