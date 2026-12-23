"""
Normalization utilities for user inputs
Ensures exact dataset values are used (casefold comparison with aliases)
"""
from typing import List, Tuple
from core.errors import TwiggyError
from utils.constants import CITIES, ALLERGENS, DIETS, CITY_CENTERS


def normalize_city(city: str) -> str:
    """
    Normalize city name to exact dataset value
    Uses casefold() for case-insensitive comparison
    Raises error if city not found
    """
    city_lower = city.casefold()
    if city_lower in CITIES:
        return CITIES[city_lower]
    
    raise TwiggyError(
        "INVALID_CITY",
        f"City '{city}' not supported. Valid cities: {', '.join(CITIES.values())}",
        400
    )


def normalize_allergens(allergens: List[str]) -> List[str]:
    """
    Normalize allergen list to exact dataset values
    Uses casefold() for case-insensitive comparison with alias support
    Raises error if any allergen not found
    """
    normalized = []
    for allergen in allergens:
        allergen_lower = allergen.casefold()
        if allergen_lower in ALLERGENS:
            normalized.append(ALLERGENS[allergen_lower])
        else:
            raise TwiggyError(
                "INVALID_ALLERGEN",
                f"Allergen '{allergen}' not recognized. Valid allergens: {', '.join(set(ALLERGENS.values()))}",
                400
            )
    
    # Remove duplicates, preserve order
    seen = set()
    result = []
    for item in normalized:
        if item not in seen:
            seen.add(item)
            result.append(item)
    
    return result


def normalize_diet(diet: str) -> str:
    """
    Normalize diet to exact dataset value
    Uses casefold() for case-insensitive comparison with alias support
    Raises error if diet not found
    """
    diet_lower = diet.casefold()
    if diet_lower in DIETS:
        return DIETS[diet_lower]
    
    raise TwiggyError(
        "INVALID_DIET",
        f"Diet '{diet}' not recognized. Valid diets: {', '.join(set(DIETS.values()))}",
        400
    )


def get_city_center(city: str) -> Tuple[float, float]:
    """
    Get city center coordinates
    city must be normalized first (use normalize_city())
    """
    if city not in CITY_CENTERS:
        raise TwiggyError(
            "INVALID_CITY",
            f"City '{city}' coordinates not found",
            400
        )
    
    return CITY_CENTERS[city]
