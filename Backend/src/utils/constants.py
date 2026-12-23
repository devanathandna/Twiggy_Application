"""
Constants for Twiggy Genie
Exact dataset values and business constants
"""

# ============= Business Constants =============

DELIVERY_FEE = 20  # Flat delivery fee in INR
DELIVERY_SPEED_KM_PER_MIN = 0.5  # 30 km/h = 0.5 km/min
CONFIRMATION_EXPIRY_MINUTES = 10
HIGH_VALUE_ORDER_THRESHOLD = 2000  # INR
MAX_QUANTITY_PER_ITEM = 20
TOKEN_EXPIRY_DAYS = 30

# ============= Exact Dataset Values (normalized names) =============

# Cities with exact capitalization from dataset
CITIES = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "mumbai": "Mumbai",
    "delhi": "Delhi",
    "hyderabad": "Hyderabad",
    "chennai": "Chennai",
    "pune": "Pune"
}

# City center coordinates (lat, lng) for eval token users
CITY_CENTERS = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.7041, 77.1025),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567)
}

# Allergens - exact values from dataset
ALLERGENS = {
    "dairy": "dairy",
    "egg": "egg",
    "gluten": "gluten",
    "peanut": "peanut",
    "shellfish": "shellfish",
    "soy": "soy",
    "tree_nut": "tree_nut",
    # Common aliases
    "peanuts": "peanut",
    "eggs": "egg",
    "treenut": "tree_nut",
    "tree nut": "tree_nut",
    "tree nuts": "tree_nut",
    "nuts": "tree_nut"
}

# Diets - exact values from dataset
DIETS = {
    "veg": "veg",
    "jain": "jain",
    "eggetarian": "eggetarian",
    "nonveg": "nonveg",
    # Common aliases
    "vegetarian": "veg",
    "non-veg": "nonveg",
    "non_veg": "nonveg",
    "non-vegetarian": "nonveg",
    "non vegetarian": "nonveg",
    "eggitarian": "eggetarian"
}

# Order status progression (placed_at -> delivered_at = 40 min)
ORDER_STATUS_TIMELINE = {
    "PLACED": 0,       # 0-5 min
    "ACCEPTED": 5,     # 5-10 min
    "PREPARING": 10,   # 10-20 min
    "OUT_FOR_DELIVERY": 20,  # 20-35 min
    "DELIVERED": 40    # 40 min
    # CANCELLED can happen any time before DELIVERED
}
