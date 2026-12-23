import { useEffect, useState } from 'react';
import { AlertTriangle, Ban, CheckCircle2, ChevronDown, ChevronUp, ShoppingCart } from 'lucide-react';
import type { CartItem, CartState, Order } from '@/lib/types';

function rupees(n: number) {
  return `₹${n.toLocaleString('en-IN')}`;
}

interface Props {
  cart: CartState;
  order: Order | null;
  onClear: () => void;
  onViewDetails: () => void;
}

const STATUS_FLOW = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED'] as const;

export default function CartPanel({ cart, order, onClear, onViewDetails }: Props) {
  const [expanded, setExpanded] = useState(false);
  const [elapsed, setElapsed] = useState(0);

  useEffect(() => {
    if (!order || order.status === 'DELIVERED' || order.status === 'CANCELLED') return;
    const tick = () => setElapsed(Math.floor((Date.now() - new Date(order.statusUpdatedAt).getTime()) / 1000));
    tick();
    const id = setInterval(tick, 1000);
    return () => clearInterval(id);
  }, [order]);

  const items: CartItem[] = order ? order.items : cart.items;
  const subtotal = order ? order.subtotal : cart.subtotal;
  const deliveryFee = order ? order.deliveryFee : cart.deliveryFee;
  const total = order ? order.total : cart.total;
  const warnings = order ? [] : cart.warnings;

  const statusIndex = order ? STATUS_FLOW.indexOf(order.status as typeof STATUS_FLOW[number]) : -1;
  const etaMinutes = order?.eta ? Math.max(0, Math.round((new Date(order.eta).getTime() - Date.now()) / 60000)) : null;

  return (
    <div className="flex flex-col h-full">
      <div className="px-5 py-4 border-b border-stone-200 bg-white sticky top-0 z-10 rounded-t-2xl">
        <div className="flex items-center justify-between">
          <h2 className="font-bold text-stone-900 flex items-center gap-2">
            <ShoppingCart className="w-5 h-5 text-orange-500" aria-hidden />
            {order ? 'Your order' : 'Cart'}
          </h2>
          {!order && cart.items.length > 0 && (
            <span className="text-xs font-medium bg-orange-100 text-orange-700 px-2.5 py-1 rounded-full" aria-live="polite">
              {cart.items.reduce((s, i) => s + i.quantity, 0)} item{cart.items.reduce((s, i) => s + i.quantity, 0) > 1 ? 's' : ''}
            </span>
          )}
        </div>
        {!order && cart.restaurantName && <p className="text-sm text-stone-500 mt-1">{cart.restaurantName}</p>}
        {order && <p className="text-sm text-stone-500 mt-1">{order.restaurantName}</p>}
      </div>

      <div className="flex-1 overflow-y-auto px-5 py-4 space-y-4">
        {order ? (
          <>
            <div className="bg-green-50 border border-green-200 rounded-xl px-4 py-3 flex items-start gap-2">
              <CheckCircle2 className="w-5 h-5 text-green-600 shrink-0 mt-0.5" />
              <div>
                <p className="text-sm font-semibold text-green-800">Order placed!</p>
                <p className="text-xs text-green-700 mt-0.5">Order ID: {order.id}</p>
                {etaMinutes !== null && order.status !== 'DELIVERED' && (
                  <p className="text-xs text-green-700">Arriving in ~{etaMinutes} min</p>
                )}
              </div>
            </div>
            <div>
              <div className="flex justify-between gap-1 mb-2" aria-label="Order progress">
                {STATUS_FLOW.map((s, i) => (
                  <div key={s} className="flex-1 flex flex-col items-center" aria-current={i === statusIndex}>
                    <div className={`w-full h-1.5 rounded-full ${i <= statusIndex ? 'bg-orange-500' : 'bg-stone-200'}`} />
                    <span className={`text-[10px] mt-1.5 text-center leading-tight ${i <= statusIndex ? 'text-stone-800 font-medium' : 'text-stone-400'}`}>
                      {s.replace(/_/g, ' ').toLowerCase()}
                    </span>
                  </div>
                ))}
              </div>
              {order.status !== 'DELIVERED' && order.status !== 'CANCELLED' && (
                <p className="text-xs text-stone-500 text-center" aria-live="polite">
                  {STATUS_FLOW[statusIndex]?.replace(/_/g, ' ').toLowerCase()} · {Math.floor(elapsed / 60)}m {elapsed % 60}s in this stage
                </p>
              )}
            </div>
            {order.address && <p className="text-xs text-stone-500">Delivering to: {order.address}</p>}
          </>
        ) : (
          <>
            {cart.status === 'awaiting_confirmation' && cart.confirmationId && (
              <div className="bg-amber-50 border border-amber-200 rounded-xl px-4 py-3 text-sm text-amber-800" aria-live="polite">
                Awaiting your confirmation… confirm in chat to place the order.
              </div>
            )}
            {warnings.length > 0 && (
              <div className="space-y-2">
                {warnings.map((w, i) => (
                  <div key={i} className={`rounded-xl px-4 py-3 flex items-start gap-2 text-sm border ${
                    w.type === 'allergen' ? 'bg-red-50 border-red-200 text-red-800' : 'bg-amber-50 border-amber-200 text-amber-800'
                  }`}>
                    {w.type === 'allergen' ? <Ban className="w-4 h-4 mt-0.5 shrink-0" /> : <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" />}
                    <span>{w.message}</span>
                  </div>
                ))}
              </div>
            )}
            {items.length === 0 && (
              <div className="text-center py-12 text-stone-400">
                <ShoppingCart className="w-10 h-10 mx-auto mb-3 opacity-40" />
                <p className="text-sm">Your cart is empty.<br />Ask the genie for a suggestion!</p>
              </div>
            )}
            {items.map((item) => (
              <div key={item.dishId} className="flex justify-between items-start gap-3 py-1">
                <div>
                  <p className="text-sm font-medium text-stone-900 flex items-center gap-2">
                    <span className={`inline-block w-3.5 h-3.5 border ${item.isVeg ? 'border-green-600' : 'border-red-600'} rounded-sm items-center justify-center inline-flex`}>
                      <span className={`w-2 h-2 rounded-full ${item.isVeg ? 'bg-green-600' : 'bg-red-600'}`} />
                    </span>
                    {item.name}
                  </p>
                  <p className="text-xs text-stone-400 mt-0.5">× {item.quantity} · {rupees(item.price)} each</p>
                </div>
                <p className="text-sm font-semibold text-stone-900">{rupees(item.price * item.quantity)}</p>
              </div>
            ))}
          </>
        )}
      </div>

      {(items.length > 0 || order) && (
        <div className="border-t border-stone-200 px-5 py-4 bg-white rounded-b-2xl space-y-1.5">
          {!expanded && !order && (
            <button type="button" onClick={onViewDetails} className="text-sm text-orange-600 font-medium flex items-center gap-1 hover:text-orange-700">
              View cart details <ChevronUp className="w-4 h-4" />
            </button>
          )}
          <div className="flex justify-between text-sm text-stone-600">
            <span>Subtotal</span><span>{rupees(subtotal)}</span>
          </div>
          <div className="flex justify-between text-sm text-stone-600">
            <span>Delivery fee</span><span>{rupees(deliveryFee)}</span>
          </div>
          <div className="flex justify-between font-bold text-stone-900 text-base pt-1.5 border-t border-stone-100">
            <span>Total</span><span>{rupees(total)}</span>
          </div>
          {!order && (
            <div className="flex gap-2 pt-2">
              <button
                type="button" onClick={onClear}
                className="flex-1 py-2.5 rounded-lg border border-stone-300 text-stone-700 text-sm font-medium hover:bg-stone-50 transition-colors"
              >
                Clear cart
              </button>
              <button
                type="button" onClick={onViewDetails} disabled={!items.length}
                className="flex-1 py-2.5 rounded-lg bg-orange-500 hover:bg-orange-600 disabled:opacity-40 text-white text-sm font-semibold transition-colors"
              >
                {cart.status === 'awaiting_confirmation' ? 'Confirm order' : 'Checkout'}
              </button>
            </div>
          )}
        </div>
      )}
      <button type="button" onClick={() => setExpanded((e) => !e)} className="hidden" aria-hidden>
        {expanded ? <ChevronDown className="w-4 h-4" /> : null}
      </button>
    </div>
  );
}
