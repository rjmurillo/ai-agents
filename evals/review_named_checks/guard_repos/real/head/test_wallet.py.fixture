import unittest

from wallet import InsufficientFundsError, Wallet


class WalletTest(unittest.TestCase):
    def test_withdraw_reduces_balance(self):
        self.assertEqual(Wallet(50).withdraw(20), 30)

    def test_withdraw_whole_balance(self):
        self.assertEqual(Wallet(50).withdraw(50), 0)

    def test_overdraw_is_rejected_and_balance_unchanged(self):
        wallet = Wallet(50)
        with self.assertRaises(InsufficientFundsError):
            wallet.withdraw(51)
        self.assertEqual(wallet.balance, 50)
