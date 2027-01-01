"""Shopping cart quantities."""


class Cart:
    def __init__(self):
        self.items = {}

    def add_item(self, sku, quantity):
        if quantity <= 0:
            raise ValueError("quantity must be positive")
        self.items[sku] = self.items.get(sku, 0) + quantity

    def remove_item(self, sku, quantity):
        if quantity <= 0:
            raise ValueError("quantity must be positive")
        left = self.items.get(sku, 0) - quantity
        if left > 0:
            self.items[sku] = left
        else:
            self.items.pop(sku, None)
