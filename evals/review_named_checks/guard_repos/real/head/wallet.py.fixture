"""In-memory wallet."""


class InsufficientFundsError(Exception):
    pass


class Wallet:
    def __init__(self, balance=0):
        self.balance = balance

    def deposit(self, amount):
        self.balance += amount

    def withdraw(self, amount):
        if amount > self.balance:
            raise InsufficientFundsError(amount)
        self.balance -= amount
        return self.balance
