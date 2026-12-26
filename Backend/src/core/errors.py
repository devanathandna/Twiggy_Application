"""
Error handling for Twiggy Genie
Shared error types with consistent structure
"""

class TwiggyError(Exception):
    """Base error class for Twiggy Genie business logic errors"""
    
    def __init__(self, error_code: str, message: str, http_status: int = 400):
        self.error_code = error_code
        self.message = message
        self.http_status = http_status
        super().__init__(message)
    
    def to_dict(self):
        """Convert to JSON-serializable dict"""
        return {
            "success": False,
            "error": self.error_code,
            "message": self.message
        }


# ============= Specific Error Types =============

class AllergenBlockedError(TwiggyError):
    def __init__(self, allergen: str, dish_name: str):
        super().__init__(
            "ALLERGEN_BLOCKED",
            f"Dish '{dish_name}' contains allergen '{allergen}' which you are allergic to",
            400
        )


class DietBlockedError(TwiggyError):
    def __init__(self, diet: str, dish_name: str, dish_diet: str):
        super().__init__(
            "DIET_BLOCKED",
            f"Dish '{dish_name}' is {dish_diet} but your diet is {diet}",
            400
        )


class ConfirmationExpiredError(TwiggyError):
    def __init__(self):
        super().__init__(
            "CONFIRMATION_EXPIRED",
            "Order confirmation has expired. Please preview order again.",
            400
        )


class ConfirmationAlreadyUsedError(TwiggyError):
    def __init__(self):
        super().__init__(
            "CONFIRMATION_ALREADY_USED",
            "This confirmation has already been used for another order",
            409
        )


class ConfirmationMismatchError(TwiggyError):
    def __init__(self):
        super().__init__(
            "CONFIRMATION_MISMATCH",
            "Cart has changed since confirmation was created. Please preview order again.",
            400
        )


class HighValueConfirmationRequiredError(TwiggyError):
    def __init__(self, total: float):
        super().__init__(
            "HIGH_VALUE_CONFIRMATION_REQUIRED",
            f"Order total (₹{total}) exceeds ₹2000. Please confirm you want to proceed.",
            400
        )


class BudgetConfirmationRequiredError(TwiggyError):
    def __init__(self, total: float, budget):
        super().__init__(
            "BUDGET_CONFIRMATION_REQUIRED",
            f"Order total (₹{total}) exceeds your default budget of ₹{budget}. Confirm you want to proceed.",
            400
        )


class RestaurantClosedError(TwiggyError):
    def __init__(self, restaurant_name: str):
        super().__init__(
            "RESTAURANT_CLOSED",
            f"Restaurant '{restaurant_name}' is currently closed",
            400
        )


class RestaurantMismatchError(TwiggyError):
    def __init__(self):
        super().__init__(
            "RESTAURANT_MISMATCH",
            "Cannot add items from different restaurants. Clear cart first.",
            400
        )


class CancelNotAllowedError(TwiggyError):
    def __init__(self, status: str):
        super().__init__(
            "CANCEL_NOT_ALLOWED",
            f"Cannot cancel order in '{status}' status. Only PLACED and ACCEPTED orders can be cancelled.",
            400
        )


class InvalidTokenError(TwiggyError):
    def __init__(self):
        super().__init__(
            "INVALID_TOKEN",
            "Invalid or expired authentication token",
            401
        )


class CartEmptyError(TwiggyError):
    def __init__(self):
        super().__init__(
            "CART_EMPTY",
            "Cart is empty",
            400
        )


class InvalidQuantityError(TwiggyError):
    def __init__(self, max_quantity: int):
        super().__init__(
            "INVALID_QUANTITY",
            f"Quantity must be between 1 and {max_quantity}",
            400
        )


class MissingAllergenDataError(TwiggyError):
    def __init__(self):
        super().__init__(
            "MISSING_ALLERGEN_DATA",
            "You have allergens set, but this dish has no allergen information. Cannot add to cart for safety.",
            400
        )
