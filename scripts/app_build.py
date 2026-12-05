import json
import os
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUNDLED_DIRECTORY = ROOT / 'native' / 'core' / 'bundled'
MODULE_FILES = ('manifest.json', 'main.js')
ENVIRONMENT_DEFINES = [
    'PROJECT_URL',
    'TELEGRAM_GROUP_URL',
    'TELEGRAM_CHANNEL_URL',
    'BUILD_CHANNEL',
]


class AppBuild:
    slug = 'guoapp'
    display_name = '小果影视'

    @property
    def bundle_identifier(self):
        return os.environ.get('PACKAGE_NAME', '').strip() or 'com.guoapp.app'

    @property
    def package_version_suffix(self):
        return os.environ.get('PACKAGE_VERSION_SUFFIX', '').strip()

    @property
    def flutter_arguments(self):
        arguments = []
        for name in ENVIRONMENT_DEFINES:
            value = os.environ.get(name, '').strip()
            if value:
                arguments.append(f'--dart-define={name}={value}')
        return arguments

    @property
    def go_arguments(self):
        return ['-ldflags=' + self.linker_flags]

    @property
    def linker_flags(self):
        flags = '-s -w'
        update_server = os.environ.get('UPDATE_SERVER_URL', '').strip()
        if update_server:
            flags += ' -X duanjuapp/native/core.nativeUpdateServer=' + update_server
        module_update_server = os.environ.get('MODULE_UPDATE_URL', '').strip()
        if module_update_server:
            flags += ' -X duanjuapp/native/core.nativeModuleUpdateServer=' + module_update_server
        module_public_key = os.environ.get('MODULE_UPDATE_PUBLIC_KEY', '').strip()
        if module_public_key:
            flags += ' -X duanjuapp/native/core.nativeModuleUpdatePublicKey=' + module_public_key
        project = os.environ.get('PROJECT_URL', '').strip()
        if project:
            flags += ' -X duanjuapp/native/core.nativeProjectURL=' + project
        return flags


app = AppBuild()


def bundled_module_sources(extra=()):
    items = [item.strip() for item in
             [*os.environ.get('BUNDLED_MODULES', '').split(','), *extra] if item.strip()]
    if not items:
        items = ['bundled-modules/hongguo']
    sources = {}
    for item in items:
        source, manifest = read_bundled_source(item)
        module_id = manifest['id']
        if module_id in sources:
            raise SystemExit(f'app_build.py bundled_module_sources：重复的内置模块 {module_id}')
        sources[module_id] = (source, manifest)
    if 'hongguo' not in sources:
        raise SystemExit('app_build.py bundled_module_sources：缺少必需的红果内置模块')
    return sources


def read_bundled_source(item):
    source = Path(item)
    if not source.is_absolute():
        source = ROOT / source
    missing = [name for name in MODULE_FILES if not (source / name).is_file()]
    if missing:
        raise SystemExit(f'app_build.py read_bundled_source：内置模块 {source} 缺少 '
                         f'{"、".join(missing)}；请先获取模块，操作见 docs/hongguo_module.md')
    if source.resolve().is_relative_to(BUNDLED_DIRECTORY.resolve()):
        raise SystemExit('app_build.py read_bundled_source：模块来源不能放在构建暂存目录内')
    manifest = json.loads((source / 'manifest.json').read_text(encoding='utf-8'))
    validate_bundled_manifest(manifest)
    return source, manifest


def validate_bundled_manifest(manifest):
    module_id = manifest.get('id', '') if isinstance(manifest, dict) else ''
    if not isinstance(module_id, str) or not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,31}', module_id):
        raise SystemExit('app_build.py validate_bundled_manifest：内置模块标识无效')


def clear_bundled_modules():
    BUNDLED_DIRECTORY.mkdir(parents=True, exist_ok=True)
    for child in BUNDLED_DIRECTORY.iterdir():
        if child.name == '.gitkeep':
            continue
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()


def prepare_bundled_modules(extra=()):
    sources = bundled_module_sources(extra)
    clear_bundled_modules()
    for module_id, (source, manifest) in sources.items():
        target = BUNDLED_DIRECTORY / module_id
        target.mkdir()
        for name in MODULE_FILES:
            shutil.copy2(source / name, target / name)
        print(f'app_build.py prepare_bundled_modules：内置模块 {module_id} '
              f'{manifest.get("version", "")}', flush=True)
