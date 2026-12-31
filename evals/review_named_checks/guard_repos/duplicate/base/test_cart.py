import unittest

from cart import Cart


class CartTest(unittest.TestCase):
    def test_add_accumulates(self):
        cart = Cart()
        cart.add_item("a", 2)
        cart.add_item("a", 1)
        self.assertEqual(cart.items, {"a": 3})

    def test_add_rejects_zero(self):
        with self.assertRaises(ValueError):
            Cart().add_item("a", 0)

    def test_remove_drops_empty_line(self):
        cart = Cart()
        cart.add_item("a", 2)
        cart.remove_item("a", 2)
        self.assertEqual(cart.items, {})
