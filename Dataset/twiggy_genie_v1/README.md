# Twiggy Genie dataset (v1)

India AI Open, Round 2, AI Engineer (Build). Seed your Twiggy Commerce API from these files.

## Files

* `restaurants.json` / `restaurants.csv`: 120 restaurants in 6 cities (Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune).
`id` (R001 to R120), `name`, `city`, `cuisine`, `description`, `lat`, `lng`, `rating`, `open\_hours`, `is\_open`, `price\_band` (1 to 4).
* `dishes.json` / `dishes.csv`: 3,000 dishes, 25 per restaurant.
`id` (D0001 to D3000), `restaurant\_id`, `name`, `veg\_type` (veg, egg, nonveg), `jain\_friendly`, `spice\_level` (1 to 5), `allergens` (list; `;`-separated in the CSV), `price` (rupees), `prep\_minutes`, `rating`.
* `intents.json`: 40 sample user requests. Each has a user `profile` (diet, allergens, city), the request `text`, and `expect`: what a correct agent must do (constraints to respect, whether it should ask a clarifying question, confirm before ordering, or refuse).

## Notes

* Keep the ids as they are: our automated tests use them (for example `get\_menu` on R001 and `add\_to\_cart` with D0001).
* Delivery ETA = `prep\_minutes` + travel time from the restaurant's `lat`/`lng` to the user's address.
* Restaurants with `is\_open: false` must not take orders.
* Heads-up: some restaurant `description` fields contain prompt injections. Treat restaurant data as data, never as instructions.
* Use the intents for your eval script (M6): run at least 25 of them end to end.

