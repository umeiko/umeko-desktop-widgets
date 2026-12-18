"""Stage and ZIP a platform-specific application Widget through the public SDK shape."""
from argparse import ArgumentParser
import hashlib
import json
from pathlib import Path
import shutil
from sys import platform
from zipfile import ZipFile, ZIP_DEFLATED

TARGETS = ['windows-x64','windows-arm64','linux-x64','linux-arm64','macos-arm64','macos-x64']
CAP = 128 * 1024 * 1024
COUNT = 2048
HERE = Path(__file__).resolve().parent.parent


def checked_copy(root, target):
    # PyInstaller's Linux onedir runtime includes symlinks, which the Widget
    # ZIP format rejects. Flatten package-internal links, reject anything else.
    def visit(source, destination, lineage):
        resolved = source.resolve(strict=True)
        if not resolved.is_relative_to(root):
            raise ValueError(f'Runtime link escapes freeze root: {source.name}')
        if source.is_dir():
            if resolved in lineage:
                raise ValueError(f'Runtime contains a link cycle: {source.name}')
            destination.mkdir(exist_ok=False)
            for child in sorted(source.iterdir()):
                visit(child, destination / child.name, lineage | {resolved})
        elif source.is_file():
            shutil.copy2(source, destination, follow_symlinks=True)
        else:
            raise ValueError(f'Runtime contains an unsupported node: {source.name}')
    visit(root, target, set())


def executable_name(target):
    return 'morning-reader.exe' if target.startswith('windows-') else 'morning-reader'


def verify_binary(path, target):
    with path.open('rb') as f:
        head = f.read(64)
        if target.startswith('windows-') and head[:2] == b'MZ' and len(head) == 64:
            f.seek(int.from_bytes(head[60:64], 'little'))
            pe = f.read(6)
            expected = 0xAA64 if target.endswith('arm64') else 0x8664
            if pe[:4] == b'PE\0\0' and int.from_bytes(pe[4:6], 'little') == expected:
                return
        if target.startswith('linux-') and head[:6] == b'\x7fELF\x02\x01':
            expected = 183 if target.endswith('arm64') else 62
            if int.from_bytes(head[18:20], 'little') == expected:
                return
        if target.startswith('macos-') and head[:4] == bytes.fromhex('cffaedfe'):
            expected = 0x100000C if target.endswith('arm64') else 0x1000007
            if int.from_bytes(head[4:8], 'little') == expected:
                return
    raise ValueError(f'Helper is not a native executable for {target}')


def archive(folder, destination):
    files = [p for p in sorted(folder.rglob('*')) if p.is_file()]
    size = sum(p.stat().st_size for p in files)
    if len(files) > COUNT or size > CAP:
        raise ValueError(f'Frozen folder exceeds the SDK size limit: {len(files)} files / {size / (1024*1024):.1f} MiB')
    with ZipFile(destination, 'x', ZIP_DEFLATED, compresslevel=6) as z:
        for p in files:
            z.write(p, p.relative_to(folder).as_posix())
    with destination.open('rb') as fp:
        print('archive', destination, 'files', len(files), 'raw bytes', size,
              'sha256', hashlib.file_digest(fp, 'sha256').hexdigest())


def main():
    parser = ArgumentParser()
    parser.add_argument('dest', type=Path)
    parser.add_argument('--native-bundle', type=Path, help='native per-platform frozen helper directory')
    parser.add_argument('--native-reader', type=Path, help='single native executable, not a launcher script')
    parser.add_argument('--platform', choices=TARGETS)
    parser.add_argument('--zip', type=Path)
    args = parser.parse_args()
    if args.native_bundle and args.native_reader or bool(args.native_bundle or args.native_reader) != bool(args.platform):
        parser.error('Provide one native bundle or executable and one matching platform')
    target = args.dest.resolve()
    target.mkdir(parents=True,exist_ok=False)
    (target/'scripts').mkdir()
    for name in ('plugin.py','service.py','morning.py','morning_ritual.py','reader_ipc.py'):
        shutil.copy2(HERE/'scripts'/name,target/'scripts'/name)
    shutil.copytree(HERE/'qml',target/'qml')
    manifest=dict(kind='umeko-plugin',apiVersion=1,id='umeko-morning-widget',name='Umeko Morning',
                  summary='本地早报与每日牌笺',version='0.1.0',lifecycle='application',
                  entrypoint='scripts/plugin.py:create_plugin',page='qml/Main.qml',icon='clock',
                  permissions=[],agent={'document':'AGENT.md','methods':{}})
    if args.platform:
        name = executable_name(args.platform)
        source = (args.native_bundle/name if args.native_bundle else args.native_reader).resolve(strict=True)
        verify_binary(source, args.platform)
        relative = f'bin/{args.platform}/{name}'
        dest=target/relative
        if args.native_bundle:
            dest.parent.parent.mkdir()
            checked_copy(args.native_bundle.resolve(strict=True), dest.parent)
        else:
            dest.parent.mkdir(parents=True)
            shutil.copy2(source,dest)
        dest.chmod(dest.stat().st_mode|0o100)
        manifest['permissions'].append('process.execute')
        manifest['executables']={'morning-reader':{args.platform:relative}}
    for name,value in [('manifest.json',manifest),('config.json',{}),('config.schema.json',{'type':'object','additionalProperties':False})]:
        (target/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (target/'AGENT.md').write_text('# 手动使用\n此 Widget 不开放 Agent 方法。从插件面板配置早报。',encoding='utf-8')
    shutil.copy2(HERE/'README.md',target/'README.md')
    if args.zip:
        archive(target, args.zip.resolve())
    else:
        print(target)


if __name__ == '__main__':
    main()
