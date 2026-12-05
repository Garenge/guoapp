import hashlib
import json
import plistlib
import re
import struct
import zipfile


def read_application(source):
    if source.is_file() and zipfile.is_zipfile(source):
        with zipfile.ZipFile(source) as archive:
            plists = [n for n in archive.namelist()
                      if re.fullmatch(r'Payload/[^/]+\.app/Info\.plist', n)]
            if len(plists) != 1:
                raise ValueError('IPA 中必须只有一个主应用')
            info = plistlib.loads(archive.read(plists[0]))
            executable = plists[0].rsplit('/', 1)[0] + '/' + info['CFBundleExecutable']
            return archive.read(executable), info
    return read_application_directory(source)


def read_application_directory(source):
    if source.is_file():
        executable = source
        plist = source.parent / 'Info.plist'
        info = plistlib.loads(plist.read_bytes()) if plist.is_file() else {}
        return executable.read_bytes(), info
    applications = [source] if source.suffix == '.app' else list(source.glob('Payload/*.app'))
    if len(applications) != 1:
        raise ValueError('请指定 IPA、解压目录、主应用 .app 或 Runner 文件')
    application = applications[0]
    info = plistlib.loads((application / 'Info.plist').read_bytes())
    return (application / info['CFBundleExecutable']).read_bytes(), info


def macho_slice(data):
    if data[:4] == b'\xcf\xfa\xed\xfe':
        return data, 0
    formats = {b'\xca\xfe\xba\xbe': ('>iiIII', 20),
               b'\xca\xfe\xba\xbf': ('>iiQQII', 32)}
    if data[:4] not in formats:
        raise ValueError('仅支持 64 位小端 Mach-O 或通用 Mach-O 可执行文件')
    format_string, stride = formats[data[:4]]
    count = struct.unpack_from('>I', data, 4)[0]
    for index in range(count):
        cpu, _, offset, size, *_ = struct.unpack_from(format_string, data, 8 + index * stride)
        if cpu == 0x100000c:
            part = data[offset:offset + size]
            if len(part) != size or part[:4] != b'\xcf\xfa\xed\xfe':
                raise ValueError('Mach-O arm64 切片无效')
            return part, offset
    raise ValueError('通用 Mach-O 中没有 arm64 切片')


class EmbeddedMachO:
    def __init__(self, data):
        try:
            self.data, self.slice_offset = macho_slice(data)
            self.segments = self.read_segments()
            self.base = next(vm for vm, start, size in self.segments if start == 0 and size)
        except (struct.error, StopIteration) as failure:
            raise ValueError('Mach-O 头部不完整或缺少有效数据段') from failure

    def read_segments(self):
        count = struct.unpack_from('<I', self.data, 16)[0]
        offset, segments = 32, []
        for _ in range(count):
            command, size = struct.unpack_from('<II', self.data, offset)
            if size < 8 or offset + size > len(self.data):
                raise ValueError('Mach-O 加载指令越界')
            if command == 0x19:
                _, vm, _, start, length = struct.unpack_from('<16sQQQQ', self.data, offset + 8)
                if start + length > len(self.data):
                    raise ValueError('Mach-O 数据段越界')
                segments.append((vm, start, length))
            offset += size
        return segments

    def pointer_offsets(self, pointer, length):
        targets = {pointer, pointer & ((1 << 36) - 1)}
        targets.update(self.base + value for value in tuple(targets))
        for vm, start, size in self.segments:
            for target in targets:
                if vm <= target and target + length <= vm + size:
                    yield start + target - vm

    def records(self, name):
        needle, start = struct.pack('<Q', len(name)), 0
        while True:
            hit = self.data.find(needle, start)
            if hit < 0:
                return
            start = hit + 1
            if hit < 8 or hit % 8 or hit + 40 > len(self.data):
                continue
            pointer = struct.unpack_from('<Q', self.data, hit - 8)[0]
            if any(self.data[p:p + len(name)] == name
                   for p in self.pointer_offsets(pointer, len(name))):
                yield hit - 8

    def extract(self, name, limit):
        candidates = {}
        for record in self.records(name.encode()):
            pointer, length = struct.unpack_from('<QQ', self.data, record + 16)
            if not 0 < length <= limit:
                continue
            for offset in self.pointer_offsets(pointer, length):
                content = self.data[offset:offset + length]
                if not valid_content(name, content):
                    continue
                candidates[content] = {'offset': offset + self.slice_offset,
                                       'length': length}
        if len(candidates) != 1:
            raise ValueError(f'{name} 找到 {len(candidates)} 份候选内容，停止提取')
        content, location = next(iter(candidates.items()))
        return content, {**location, 'sha256': hashlib.sha256(content).hexdigest()}


def valid_content(name, content):
    try:
        text = content.decode('utf-8')
        if '\0' in text:
            return False
        if name.endswith('/manifest.json'):
            manifest = json.loads(text)
            return isinstance(manifest, dict) and manifest.get('runtime') == 'js'
        return 'module.exports' in text
    except (ValueError, UnicodeError):
        return False


def extract_module(data, module_id):
    image = EmbeddedMachO(data)
    extracted, locations = {}, {}
    for name, limit in [('manifest.json', 64 << 10), ('main.js', 4 << 20)]:
        content, location = image.extract(f'bundled/{module_id}/{name}', limit)
        extracted[name], locations[name] = content, location
    manifest = json.loads(extracted['manifest.json'])
    if manifest.get('id') != module_id or manifest.get('api') != 1:
        raise ValueError('模块标识不匹配或模块 API 版本不受当前应用支持')
    if not re.fullmatch(r'\d+\.\d+\.\d+', manifest.get('version', '')):
        raise ValueError('模块版本号无效')
    return extracted, locations, manifest
