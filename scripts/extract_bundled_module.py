import argparse
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

from ipa_modules import extract_module, read_application

ROOT = Path(__file__).resolve().parents[1]


def write_module(output, extracted, metadata):
    for name, content in extracted.items():
        target = output / name
        if target.exists() and target.read_bytes() != content:
            raise ValueError(f'{target} 已存在不同内容，请用 --output 指定新的目录')
    output.mkdir(parents=True, exist_ok=True)
    for name, content in extracted.items():
        (output / name).write_bytes(content)
    (output / 'extraction.json').write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    package = output / f'{metadata["module"]}-{metadata["module_version"]}.zip'
    with zipfile.ZipFile(package, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, content in extracted.items():
            entry = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, content)
    return package


def arguments():
    parser = argparse.ArgumentParser(description='从 iOS 安装包提取 Go 内嵌 JS 站源模块')
    parser.add_argument('source', type=Path, help='IPA、解压目录、.app 或 Runner')
    parser.add_argument('--module', default='hongguo')
    parser.add_argument('--output', type=Path)
    return parser.parse_args()


def extraction_metadata(source, data, info, locations, manifest):
    return {
        'format': 1, 'module': manifest['id'], 'module_version': manifest['version'],
        'source_name': source.name,
        'app_version': info.get('CFBundleShortVersionString'),
        'app_build': info.get('CFBundleVersion'),
        'executable_sha256': hashlib.sha256(data).hexdigest(), 'files': locations,
    }


def main():
    args = arguments()
    if not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,31}', args.module):
        raise ValueError('模块标识无效')
    source = args.source.expanduser().resolve()
    data, info = read_application(source)
    extracted, locations, manifest = extract_module(data, args.module)
    metadata = extraction_metadata(source, data, info, locations, manifest)
    output = (args.output or ROOT / 'bundled-modules' / args.module).expanduser().resolve()
    package = write_module(output, extracted, metadata)
    print(f'extract_bundled_module.py main：已提取 {args.module} {manifest["version"]} 到 {output}')
    print(f'extract_bundled_module.py main：手动安装包 {package}')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, zipfile.BadZipFile) as failure:
        sys.exit(f'extract_bundled_module.py main：提取失败：{failure}')
