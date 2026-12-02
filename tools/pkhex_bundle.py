"""Read only PKHeX.Core.dll from a supported .NET single-file bundle.

Format: dotnet/runtime Microsoft.NET.HostModel/Bundle/{Manifest,FileEntry}.cs.
Embedded paths never become filesystem paths. Unknown formats fail closed.
"""
from __future__ import annotations

import io
import struct
import zlib

SIGNATURE = bytes.fromhex('8b1202b96a612038727b930214d7a03213f5b9e6efae3318ee3b2dce24b36aae')
MAX_CORE_BYTES = 64 * 1024 * 1024


def read_string(stream: io.BytesIO) -> str:
    length = 0
    for shift in range(0, 35, 7):
        value = stream.read(1)
        if not value:
            raise ValueError('Truncated bundle string.')
        length |= (value[0] & 127) << shift
        if value[0] < 128:
            if length > 4096:
                raise ValueError('Bundle string exceeds limit.')
            raw = stream.read(length)
            if len(raw) != length:
                raise ValueError('Truncated bundle string.')
            return raw.decode('utf-8', errors='strict')
    raise ValueError('Invalid bundle string length.')


def extract_core(bundle: bytes) -> bytes:
    marker = bundle.find(SIGNATURE)
    if marker < 8 or bundle.find(SIGNATURE, marker + 1) >= 0:
        raise ValueError('Expected exactly one .NET bundle signature.')
    header = struct.unpack_from('<q', bundle, marker - 8)[0]
    if not marker + len(SIGNATURE) <= header <= len(bundle) - 12:
        raise ValueError('Invalid bundle header offset.')
    stream = io.BytesIO(bundle)
    stream.seek(header)
    major, minor, count = struct.unpack('<III', stream.read(12))
    if (major, minor) != (6, 0) or not 1 <= count <= 4096:
        raise ValueError('Unsupported bundle format; expected version 6.0.')
    read_string(stream)
    if len(stream.read(40)) != 40:
        raise ValueError('Truncated bundle header.')
    core = None
    names = set()
    for _ in range(count):
        raw = stream.read(25)
        if len(raw) != 25:
            raise ValueError('Truncated bundle entry.')
        offset, size, compressed, kind = struct.unpack('<qqqB', raw)
        name = read_string(stream)
        if name in names:
            raise ValueError('Duplicate bundle entry.')
        names.add(name)
        stored = compressed or size
        if offset < 0 or size < 0 or compressed < 0 or stored > header - offset:
            raise ValueError('Bundle entry exceeds payload bounds.')
        if name != 'PKHeX.Core.dll':
            continue
        if kind != 1 or not 1 <= size <= MAX_CORE_BYTES:
            raise ValueError('Invalid PKHeX.Core assembly entry.')
        payload = bundle[offset:offset + stored]
        if compressed:
            decoder = zlib.decompressobj(-15)
            try:
                core = decoder.decompress(payload, size + 1)
            except zlib.error as error:
                raise ValueError('Corrupt compressed Core assembly.') from error
            if not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
                raise ValueError('Invalid compressed Core assembly.')
        else:
            core = payload
        if len(core) != size or not core.startswith(b'MZ'):
            raise ValueError('Invalid Core assembly size or PE signature.')
    if core is None:
        raise ValueError('PKHeX.Core.dll is not present in the bundle.')
    return core
