import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))

from gen3_method1 import recover_method1_seeds


def generate(seed, skip_before_ivs=0):
    values = []
    for _ in range(4 + skip_before_ivs):
        seed = (1103515245 * seed + 24691) % (2 ** 32)
        values.append(seed // 65536)
    return values[0] | (values[1] << 16), (values[2 + skip_before_ivs] & 32767) | ((values[3 + skip_before_ivs] & 32767) << 15)


class Method1Tests(unittest.TestCase):
    def test_recover_known_forward_generated_seeds(self):
        for seed in (0, 1, 0x12345678, 0xDEADBEEF, 0xFFFFFFFF):
            with self.subTest(seed=seed):
                pid, iv_word = generate(seed)
                self.assertIn(seed, recover_method1_seeds(pid, iv_word))

    def test_ability_and_egg_bits_are_not_iv_bits(self):
        pid, iv_word = generate(0x12345678)
        self.assertEqual(recover_method1_seeds(pid, iv_word), recover_method1_seeds(pid, iv_word | 0xC0000000))

    def test_skipped_rng_call_is_not_method1(self):
        pid, iv_word = generate(0x12345678, skip_before_ivs=1)
        self.assertEqual(recover_method1_seeds(pid, iv_word), [])

    def test_reversed_pid_words_are_explicit_diagnostic_only(self):
        seed = 0x12345678
        pid, iv_word = generate(seed)
        swapped = ((pid & 65535) << 16) | (pid >> 16)
        self.assertEqual(recover_method1_seeds(swapped, iv_word), [])
        self.assertIn(seed, recover_method1_seeds(swapped, iv_word, high_word_first=True))

    def test_reject_out_of_range_fields(self):
        for pid, iv in ((-1, 0), (0, -1), (2 ** 32, 0), (0, 2 ** 32)):
            with self.assertRaises(ValueError):
                recover_method1_seeds(pid, iv)


if __name__ == '__main__':
    unittest.main()
