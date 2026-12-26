-- Second-confirmation acknowledgements for high-value / over-budget orders.
-- place_order requires these flags to be set by a prior acknowledged call,
-- so a single self-asserted boolean can no longer approve an order.
alter table confirmations
    add column if not exists high_value_acked boolean not null default false,
    add column if not exists budget_acked boolean not null default false;
