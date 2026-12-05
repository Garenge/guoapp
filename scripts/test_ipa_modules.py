import json
import plistlib
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import app_build
from extract_bundled_module import write_module
from ipa_modules import extract_module, read_application

MANIFEST = json.dumps({'id': 'hongguo', 'version': '1.0.9',
                       'runtime': 'js', 'api': 1}).encode()
SCRIPT = b'module.exports = { categories() { return []; } };\n'


def image(chained=False, duplicate=False):
    data = bytearray(4096)
    base, cursor = 0x100000000, 256
    struct.pack_into('<8I', data, 0, 0xfeedfacf, 0x100000c, 0, 2, 1, 72, 0, 0)
    struct.pack_into('<II16sQQQQiiII', data, 32, 0x19, 72, b'__TEXT',
                     base, len(data), 0, len(data), 7, 5, 0, 0)
    for index, (name, content) in enumerate([
        (b'bundled/hongguo/manifest.json', MANIFEST),
        (b'bundled/hongguo/main.js', SCRIPT),
        *([(b'bundled/hongguo/main.js', SCRIPT + b'\n')] if duplicate else []),
    ]):
        name_offset = cursor
        data[cursor:cursor + len(name)] = name
        cursor += len(name)
        content_offset = cursor
        data[cursor:cursor + len(content)] = content
        cursor += len(content)
        pointers = [name_offset, content_offset]
        pointers = [(0x20000000000000 | p) if chained else base + p for p in pointers]
        struct.pack_into('<4Q', data, 2048 + index * 48,
                         pointers[0], len(name), pointers[1], len(content))
    return bytes(data)


class ExtractionTests(unittest.TestCase):
    def test_thin_and_chained_pointers_preserve_exact_bytes(self):
        for chained in [False, True]:
            extracted, locations, manifest = extract_module(image(chained), 'hongguo')
            self.assertEqual(extracted, {'manifest.json': MANIFEST, 'main.js': SCRIPT})
            self.assertEqual(manifest['version'], '1.0.9')
            self.assertEqual(locations['main.js']['length'], len(SCRIPT))

    def test_fat_arm64_slice(self):
        header = struct.pack('>IIiiIII', 0xcafebabe, 1, 0x100000c, 0, 4096, 4096, 12)
        binary = header.ljust(4096, b'\0') + image(True)
        extracted, locations, _ = extract_module(binary, 'hongguo')
        self.assertEqual(extracted['main.js'], SCRIPT)
        self.assertGreaterEqual(locations['main.js']['offset'], 4096)

    def test_missing_and_ambiguous_modules_fail(self):
        with self.assertRaises(ValueError):
            extract_module(image(), 'missing')
        with self.assertRaisesRegex(ValueError, '2 份候选'):
            extract_module(image(duplicate=True), 'hongguo')

    def test_truncated_segment_fails(self):
        with self.assertRaises(ValueError):
            extract_module(image()[:200], 'hongguo')
        with self.assertRaises(ValueError):
            extract_module(b'\xcf\xfa\xed\xfe', 'hongguo')

    def test_ipa_input_and_safe_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            ipa = root / 'test.ipa'
            with zipfile.ZipFile(ipa, 'w') as archive:
                archive.writestr('Payload/Runner.app/Info.plist', plistlib.dumps({
                    'CFBundleExecutable': 'Runner', 'CFBundleVersion': '118'}))
                archive.writestr('Payload/Runner.app/Runner', image())
            data, info = read_application(ipa)
            self.assertEqual(info['CFBundleVersion'], '118')
            extracted, _, _ = extract_module(data, 'hongguo')
            output = root / 'hongguo'
            metadata = {'module': 'hongguo', 'module_version': '1.0.9'}
            package = write_module(output, extracted, metadata)
            with zipfile.ZipFile(package) as archive:
                self.assertEqual(set(archive.namelist()), {'manifest.json', 'main.js'})
                self.assertEqual(archive.read('main.js'), SCRIPT)
            self.assertEqual(write_module(output, extracted, metadata), package)
            with self.assertRaises(ValueError):
                write_module(output, {**extracted, 'main.js': SCRIPT + b'\n'}, metadata)
            self.assertEqual((output / 'main.js').read_bytes(), SCRIPT)


class BuildSourcesTests(unittest.TestCase):
    def test_default_local_module_and_failed_validation_preserve_staging(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            staging = root / 'native/core/bundled'
            source = root / 'bundled-modules/hongguo'
            source.mkdir(parents=True)
            staging.mkdir(parents=True)
            (source / 'manifest.json').write_bytes(MANIFEST)
            (source / 'main.js').write_bytes(SCRIPT)
            with patch.object(app_build, 'ROOT', root), \
                    patch.object(app_build, 'BUNDLED_DIRECTORY', staging), \
                    patch.dict(app_build.os.environ, {'BUNDLED_MODULES': ''}):
                app_build.prepare_bundled_modules()
                self.assertEqual((staging / 'hongguo/main.js').read_bytes(), SCRIPT)
                (source / 'main.js').unlink()
                with self.assertRaises(SystemExit):
                    app_build.prepare_bundled_modules()
                self.assertEqual((staging / 'hongguo/main.js').read_bytes(), SCRIPT)

    def test_invalid_ids_and_staging_sources_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'module'
            source.mkdir()
            (source / 'main.js').write_bytes(SCRIPT)
            with patch.dict(app_build.os.environ, {'BUNDLED_MODULES': ''}):
                (source / 'manifest.json').write_text('{"id":"../escape"}')
                with self.assertRaises(SystemExit):
                    app_build.bundled_module_sources([str(source)])
                (source / 'manifest.json').write_bytes(MANIFEST)
                with patch.object(app_build, 'BUNDLED_DIRECTORY', source.parent):
                    with self.assertRaises(SystemExit):
                        app_build.bundled_module_sources([str(source)])


if __name__ == '__main__':
    unittest.main()
