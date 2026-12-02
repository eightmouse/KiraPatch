import struct
import unittest
import zlib

from pkhex_bundle import SIGNATURE, extract_core


def bundle(entries=None, version=6):
    entries = entries or [('PKHeX.Core.dll', b'MZtest-core', False)]
    raw = bytearray(128)
    raw[24:32] = struct.pack('<q', 4096)
    raw[32:64] = SIGNATURE
    manifest = bytearray(struct.pack('<III', version, 0, len(entries)) + b'\x02id' + bytes(40))
    for name, data, compress in entries:
        if compress:
            encoder = zlib.compressobj(wbits=-15)
            payload = encoder.compress(data) + encoder.flush()
        else:
            payload = data
        offset = len(raw)
        raw.extend(payload)
        encoded = name.encode('utf-8')
        manifest.extend(struct.pack('<qqqB', offset, len(data), len(payload) if compress else 0, 1))
        manifest.extend(bytes([len(encoded)]) + encoded)
    raw.extend(bytes(4096 - len(raw)))
    return bytes(raw + manifest)


class BundleTests(unittest.TestCase):
    def test_extracts_only_core(self):
        self.assertEqual(extract_core(bundle([('../not-extracted', b'x', False),
                                               ('PKHeX.Core.dll', b'MZcore', False)])), b'MZcore')

    def test_deflate_entry(self):
        self.assertEqual(extract_core(bundle([('PKHeX.Core.dll', b'MZ' + b'x' * 500, True)])), b'MZ' + b'x' * 500)

    def test_unknown_bundle_version_rejected(self):
        with self.assertRaises(ValueError):
            extract_core(bundle(version=7))

    def test_missing_core_rejected(self):
        with self.assertRaises(ValueError):
            extract_core(bundle([('Other.dll', b'MZother', False)]))

    def test_duplicate_core_rejected(self):
        with self.assertRaises(ValueError):
            extract_core(bundle([('PKHeX.Core.dll', b'MZa', False)] * 2))

    def test_bad_pe_rejected(self):
        with self.assertRaises(ValueError):
            extract_core(bundle([('PKHeX.Core.dll', b'not-pe', False)]))

    def test_truncated_entry_rejected(self):
        with self.assertRaises(ValueError):
            extract_core(bundle()[:-3])

    def test_bad_payload_bounds_rejected(self):
        data = bytearray(bundle())
        struct.pack_into('<q', data, 4096 + 12 + 3 + 40, 50000)
        with self.assertRaises(ValueError):
            extract_core(bytes(data))

    def test_missing_or_duplicate_marker_rejected(self):
        for raw in (bytes(400), bundle() + SIGNATURE):
            with self.subTest(raw_size=len(raw)), self.assertRaises(ValueError):
                extract_core(raw)
