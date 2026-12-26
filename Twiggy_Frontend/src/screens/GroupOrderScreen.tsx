import { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, Copy, Loader2, Minus, Plus, Search, Sparkles, Trash2, Users, X } from 'lucide-react';
import { apiClient } from '@/lib/api';

interface GroupItem {
  dish_id: string;
  name: string;
  quantity: number;
  price: number;
  veg_type?: string;
  allergens?: string[] | null;
}

interface GroupData {
  token: string;
  status: string;
  expired: boolean;
  is_host: boolean;
  restaurant: { id: string; name: string; cuisine?: string; is_open?: boolean; rating?: number } | null;
  items: GroupItem[];
  subtotal: number;
  delivery_fee: number;
  total: number;
  expires_at?: string;
  order_id?: string | null;
}

interface Dish {
  id: string;
  name: string;
  price: number;
  veg_type?: string;
  spice_level?: number;
  jain_friendly?: boolean;
  allergens?: string[] | null;
  prep_minutes?: number;
}

interface RestaurantHit {
  id: string;
  name: string;
  cuisine?: string;
  rating?: number;
  eta_minutes?: number;
  is_open?: boolean;
}

function rupees(n: number) {
  return `₹${n.toLocaleString('en-IN')}`;
}

function getTokenFromPath(): string {
  const m = window.location.pathname.match(/\/group\/([A-Za-z0-9_\-]+)/);
  return m ? m[1] : '';
}

export default function GroupOrderScreen() {
  const token = getTokenFromPath();
  const [group, setGroup] = useState<GroupData | null>(null);
  const [menu, setMenu] = useState<Dish[]>([]);
  const [menuLoading, setMenuLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const [checkoutDone, setCheckoutDone] = useState<string | null>(null);
  const [restaurantPicker, setRestaurantPicker] = useState(false);
  const [restQuery, setRestQuery] = useState('');
  const [restResults, setRestResults] = useState<RestaurantHit[]>([]);
  const [searching, setSearching] = useState(false);

  const refresh = useCallback(async () => {
    if (!token) return;
    const g = await apiClient.getGroup(token);
    setGroup(g);
    return g as GroupData;
  }, [token]);

  useEffect(() => {
    if (!token) { setError('Invalid group link.'); return; }
    refresh().catch((e) => setError(e instanceof Error ? e.message : 'Group not found.'));
  }, [token, refresh]);

  useEffect(() => {
    if (!group?.restaurant?.id) { setMenu([]); return; }
    setMenuLoading(true);
    apiClient.getMenu(group.restaurant.id)
      .then((data) => setMenu(data?.dishes || []))
      .catch(() => setMenu([]))
      .finally(() => setMenuLoading(false));
  }, [group?.restaurant?.id]);

  const itemQty = (dishId: string) => group?.items.find((i) => i.dish_id === dishId)?.quantity ?? 0;

  const mutate = async (fn: () => Promise<{ group: GroupData }>) => {
    setBusy(true);
    try {
      const res = await fn();
      setGroup(res.group);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Something went wrong.');
    } finally {
      setBusy(false);
    }
  };

  const addDish = (dish: Dish) => mutate(() => apiClient.addGroupItem(token, dish.id, 1, 'add'));
  const changeQty = (item: GroupItem, delta: number) =>
    mutate(() => apiClient.addGroupItem(token, item.dish_id, Math.max(0, item.quantity + delta), 'set'));

  const pickRestaurant = async (r: RestaurantHit) => {
    setRestaurantPicker(false);
    setRestQuery('');
    setRestResults([]);
    await mutate(() => apiClient.setGroupRestaurant(token, r.id));
  };

  const searchRestaurants = async () => {
    if (!restQuery.trim()) return;
    setSearching(true);
    try {
      const data = await apiClient.searchRestaurants({ query: restQuery.trim(), max_eta: 60 });
      setRestResults((data?.restaurants || []).slice(0, 8));
    } catch {
      setRestResults([]);
    } finally {
      setSearching(false);
    }
  };

  const copyLink = async () => {
    const url = `${window.location.origin}/group/${token}`;
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      window.prompt('Copy this invite link:', url);
    }
  };

  const checkout = async () => {
    setBusy(true);
    try {
      let res = await apiClient.checkoutGroup(token);
      if (res?.needs_confirmation) {
        const msg = `Total ${rupees(res.total)}. ${res.requires_second_confirmation ? 'This is a high-value order (>₹2000). ' : ''}${res.requires_budget_confirmation ? 'This exceeds the host budget. ' : ''}Confirm checkout?`;
        if (!window.confirm(msg)) { setBusy(false); return; }
        res = await apiClient.checkoutGroup(token, !!res.requires_second_confirmation, !!res.requires_budget_confirmation);
      }
      if (res?.success) {
        setCheckoutDone(res.order_id || 'done');
        await refresh();
      } else {
        setError(res?.message || 'Checkout failed.');
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Checkout failed.');
    } finally {
      setBusy(false);
    }
  };

  if (error && !group) {
    return (
      <div className="min-h-screen bg-stone-50 flex items-center justify-center p-6">
        <div className="bg-white rounded-2xl border border-stone-200 p-8 max-w-sm text-center">
          <Users className="w-10 h-10 text-stone-300 mx-auto mb-3" />
          <p className="text-stone-700 font-medium">{error}</p>
        </div>
      </div>
    );
  }

  if (!group) {
    return (
      <div className="min-h-screen bg-stone-50 flex items-center justify-center">
        <Loader2 className="w-8 h-8 animate-spin text-orange-500" />
      </div>
    );
  }

  const closed = group.status !== 'open' || group.expired;
  const shareUrl = `${window.location.origin}/group/${token}`;

  return (
    <div className="min-h-screen bg-stone-50">
      <header className="bg-white border-b border-stone-200 px-4 sm:px-6 py-4">
        <div className="max-w-3xl mx-auto flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-white border border-stone-200 flex items-center justify-center overflow-hidden">
              <img src="/twiggy_genie_icon.png" alt="" className="w-7 h-7 object-contain" />
            </div>
            <div>
              <h1 className="font-bold text-stone-900 leading-tight flex items-center gap-1.5">
                Group order <Users className="w-4 h-4 text-orange-500" />
              </h1>
              <p className="text-xs text-stone-400">{group.restaurant?.name ?? 'Pick a restaurant to start'}</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button" onClick={copyLink}
              className="flex items-center gap-1.5 text-sm font-medium px-3 py-2 rounded-lg border border-stone-300 text-stone-600 hover:border-orange-400 hover:text-orange-600 transition-colors"
            >
              {copied ? <CheckCircle2 className="w-4 h-4 text-green-600" /> : <Copy className="w-4 h-4" />}
              {copied ? 'Copied!' : 'Invite'}
            </button>
            {group.is_host && group.status === 'open' && !group.expired && (
              <button
                type="button" onClick={async () => { if (window.confirm('Cancel this group order?')) { await apiClient.cancelGroup(token).catch(() => {}); await refresh(); } }}
                className="p-2 rounded-lg text-stone-400 hover:text-red-500 hover:bg-red-50 transition-colors"
                aria-label="Cancel group order"
              >
                <Trash2 className="w-4 h-4" />
              </button>
            )}
          </div>
        </div>
      </header>

      <main className="max-w-3xl mx-auto px-4 sm:px-6 py-6 space-y-6">
        {closed && (
          <div className="bg-amber-50 border border-amber-200 text-amber-800 rounded-xl px-4 py-3 text-sm">
            {group.status === 'checked_out'
              ? `This group order was checked out${group.order_id ? ` (order ${String(group.order_id).slice(0, 8)}…)` : ''}.`
              : group.status === 'cancelled'
                ? 'This group order was cancelled by the host.'
                : 'This group link has expired.'}
          </div>
        )}
        {checkoutDone && (
          <div className="bg-green-50 border border-green-200 text-green-800 rounded-xl px-4 py-3 text-sm flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4" /> Order placed! Order ID: {checkoutDone}
          </div>
        )}
        {error && <div className="bg-red-50 border border-red-200 text-red-700 rounded-xl px-4 py-3 text-sm">{error}</div>}

        {!closed && (
          <section className="bg-white rounded-2xl border border-stone-200 p-4 sm:p-5">
            <div className="flex items-center justify-between mb-3">
              <h2 className="font-semibold text-stone-900">Shared cart</h2>
              <button
                type="button" onClick={() => setRestaurantPicker((v) => !v)}
                className="text-sm text-orange-600 font-medium hover:text-orange-700"
              >
                {group.restaurant ? 'Change restaurant' : 'Choose restaurant'}
              </button>
            </div>

            {restaurantPicker && (
              <div className="mb-4 rounded-xl border border-stone-200 p-3 space-y-2">
                <div className="flex gap-2">
                  <input
                    value={restQuery} onChange={(e) => setRestQuery(e.target.value)}
                    onKeyDown={(e) => { if (e.key === 'Enter') searchRestaurants(); }}
                    placeholder="Search restaurants…"
                    className="flex-1 px-3 py-2 rounded-lg border border-stone-300 text-sm focus:outline-none focus:ring-2 focus:ring-orange-400"
                  />
                  <button type="button" onClick={searchRestaurants} disabled={searching} className="px-3 py-2 rounded-lg bg-orange-500 text-white text-sm disabled:opacity-50">
                    {searching ? <Loader2 className="w-4 h-4 animate-spin" /> : <Search className="w-4 h-4" />}
                  </button>
                </div>
                {restResults.map((r) => (
                  <button
                    key={r.id} type="button" onClick={() => pickRestaurant(r)}
                    className="w-full text-left px-3 py-2 rounded-lg hover:bg-stone-50 border border-transparent hover:border-stone-200"
                  >
                    <span className="text-sm font-medium text-stone-800">{r.name}</span>
                    <span className="text-xs text-stone-400 ml-2">{r.cuisine} · ★{r.rating} · {r.is_open ? 'open' : 'closed'}</span>
                  </button>
                ))}
              </div>
            )}

            {group.items.length === 0 ? (
              <p className="text-sm text-stone-400 py-4 text-center">
                {group.restaurant ? 'No items yet — friends can add dishes below.' : 'Pick a restaurant above, then friends can add dishes.'}
              </p>
            ) : (
              <div className="divide-y divide-stone-100">
                {group.items.map((item) => (
                  <div key={item.dish_id} className="flex items-center justify-between py-2.5">
                    <div className="min-w-0">
                      <p className="text-sm font-medium text-stone-800 truncate">{item.name}</p>
                      <p className="text-xs text-stone-400">{rupees(item.price)} each</p>
                    </div>
                    <div className="flex items-center gap-2">
                      <button type="button" onClick={() => changeQty(item, -1)} disabled={busy} className="w-7 h-7 rounded-lg border border-stone-300 flex items-center justify-center text-stone-500 hover:border-orange-400 disabled:opacity-40">
                        <Minus className="w-3.5 h-3.5" />
                      </button>
                      <span className="w-6 text-center text-sm font-semibold text-stone-800">{item.quantity}</span>
                      <button type="button" onClick={() => changeQty(item, 1)} disabled={busy} className="w-7 h-7 rounded-lg border border-stone-300 flex items-center justify-center text-stone-500 hover:border-orange-400 disabled:opacity-40">
                        <Plus className="w-3.5 h-3.5" />
                      </button>
                      <span className="w-16 text-right text-sm font-semibold text-stone-900">{rupees(item.price * item.quantity)}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}

            <div className="mt-4 pt-3 border-t border-stone-200 space-y-1 text-sm">
              <div className="flex justify-between text-stone-500"><span>Subtotal</span><span>{rupees(group.subtotal)}</span></div>
              <div className="flex justify-between text-stone-500"><span>Delivery fee</span><span>{rupees(group.delivery_fee)}</span></div>
              <div className="flex justify-between font-bold text-stone-900 text-base"><span>Total</span><span>{rupees(group.total)}</span></div>
            </div>

            {group.is_host ? (
              <div className="mt-4 flex gap-2">
                <button
                  type="button" onClick={checkout} disabled={busy || !group.items.length}
                  className="flex-1 bg-orange-500 hover:bg-orange-600 disabled:opacity-40 text-white font-semibold py-3 rounded-xl transition-colors flex items-center justify-center gap-2"
                >
                  {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}
                  Checkout as host
                </button>
              </div>
            ) : (
              <p className="mt-4 text-xs text-stone-400 text-center">Only the host can check out this group order.</p>
            )}
          </section>
        )}

        {!closed && group.restaurant && (
          <section>
            <h2 className="font-semibold text-stone-900 mb-3">Menu — {group.restaurant.name}</h2>
            {menuLoading ? (
              <div className="flex justify-center py-8"><Loader2 className="w-6 h-6 animate-spin text-orange-500" /></div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {menu.map((dish) => {
                  const qty = itemQty(dish.id);
                  return (
                    <div key={dish.id} className="bg-white rounded-xl border border-stone-200 p-3.5 flex items-center justify-between gap-3">
                      <div className="min-w-0">
                        <p className="text-sm font-medium text-stone-800 truncate">{dish.name}</p>
                        <p className="text-xs text-stone-400">{rupees(dish.price)}{dish.spice_level ? ` · spice ${dish.spice_level}/5` : ''}</p>
                      </div>
                      {qty > 0 ? (
                        <span className="text-sm font-bold text-orange-600">×{qty}</span>
                      ) : (
                        <button
                          type="button" onClick={() => addDish(dish)} disabled={busy}
                          className="px-3 py-1.5 rounded-lg bg-orange-500 hover:bg-orange-600 text-white text-sm font-medium disabled:opacity-40 flex items-center gap-1"
                        >
                          <Plus className="w-3.5 h-3.5" /> Add
                        </button>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </section>
        )}

        {!closed && !group.restaurant && (
          <section className="bg-white rounded-2xl border border-stone-200 p-6 text-center">
            <X className="w-8 h-8 text-stone-300 mx-auto mb-2" />
            <p className="text-sm text-stone-500">Choose a restaurant above to start adding dishes.</p>
          </section>
        )}
      </main>
    </div>
  );
}
