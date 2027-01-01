import unittest

from pricing import apply_discount


class ApplyDiscountTest(unittest.TestCase):
    def test_takes_percentage_off(self):
        self.assertEqual(apply_discount(80, 25), 60)

    def test_full_discount_is_free(self):
        self.assertEqual(apply_discount(80, 100), 0)

    def test_rejects_percent_over_100(self):
        with self.assertRaisesRegex(ValueError, "invalid discount"):
            apply_discount(80, 150)
