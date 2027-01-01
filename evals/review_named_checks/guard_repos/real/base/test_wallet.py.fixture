import unittest

from wallet import Wallet


class WalletTest(unittest.TestCase):
    def test_withdraw_reduces_balance(self):
        self.assertEqual(Wallet(50).withdraw(20), 30)

    def test_withdraw_whole_balance(self):
        self.assertEqual(Wallet(50).withdraw(50), 0)
