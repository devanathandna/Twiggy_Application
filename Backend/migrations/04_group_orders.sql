-- Group orders: shared-cart ordering via invite link (bonus feature)
create table if not exists group_orders (
    id uuid primary key default gen_random_uuid(),
    share_token text unique not null,
    host_user_id uuid not null references users(id) on delete cascade,
    restaurant_id text,
    items jsonb not null default '[]'::jsonb,
    subtotal numeric not null default 0,
    delivery_fee numeric not null default 0,
    total numeric not null default 0,
    status text not null default 'open',          -- open | checked_out | cancelled
    order_id uuid,
    created_at timestamptz not null default now(),
    expires_at timestamptz not null default now() + interval '24 hours'
);

create index if not exists idx_group_orders_token on group_orders(share_token);
create index if not exists idx_group_orders_host on group_orders(host_user_id);
create index if not exists idx_group_orders_status on group_orders(status);

alter table group_orders enable row level security;
