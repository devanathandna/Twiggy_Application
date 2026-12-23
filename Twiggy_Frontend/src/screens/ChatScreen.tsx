import { useEffect, useRef, useState } from 'react';
import { Bot, CheckCircle2, Loader2, MessageSquare, Sparkles, Trash2, User, Wrench, X } from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { apiClient } from '@/lib/api';
import {
  buildPreview, clearCart, getOrCreateConversation, loadCart, loadMessages,
  loadOrders, loadProfile, processMessage,
} from '@/lib/genie';
import type { CartPreview, CartState, ChatMessage, Order, Profile, ToolCall } from '@/lib/types';
import CartPanel from './CartPanel';

function rupees(n: number) {
  return `₹${n.toLocaleString('en-IN')}`;
}

const SUGGESTIONS = [
  'Something spicy under ₹300',
  'Recommend a veg thali',
  'Add a biryani for me',
];

export default function ChatScreen({ profile, onProfileUpdated }: { profile: Profile | null; onProfileUpdated: (p: Profile) => void }) {
  const { user, signOut } = useAuth();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [cart, setCart] = useState<CartState | null>(null);
  const [order, setOrder] = useState<Order | null>(null);
  const [thinking, setThinking] = useState(false);
  const [networkError, setNetworkError] = useState(false);
  const [cartModal, setCartModal] = useState<CartPreview | null>(null);
  const [mobileCartOpen, setMobileCartOpen] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);
  const cartRef = useRef<CartState | null>(null);

  useEffect(() => { cartRef.current = cart; }, [cart]);

  useEffect(() => {
    if (!user) return;
    (async () => {
      const convId = await getOrCreateConversation(user.id);
      const [msgs, c, orders] = await Promise.all([loadMessages(convId), loadCart(), loadOrders()]);
      setMessages(msgs);
      setCart(c);
      const active = orders.find((o) => o.status !== 'DELIVERED' && o.status !== 'CANCELLED') ?? orders[0] ?? null;
      setOrder(active);
      if (msgs.length === 0) {
        setMessages([{
          id: 'welcome', role: 'assistant',
          content: "Welcome! I'm Genie, your food-ordering genie. Tell me what you're craving — a cuisine, a dish, a budget, or just a mood.",
          toolCalls: [], cartPreview: null, orderId: null, createdAt: new Date().toISOString(),
        }]);
      }
    })().catch(() => setNetworkError(true));
  }, [user]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, thinking]);

  const refreshCartName = async (c: CartState): Promise<CartState> => {
    if (c.restaurantId && !c.restaurantName) {
      try {
        const data = await apiClient.getMenu(c.restaurantId);
        return { ...c, restaurantName: data?.restaurant?.name ?? null };
      } catch {
        return c;
      }
    }
    return c;
  };

  useEffect(() => {
    if (cart?.restaurantId) refreshCartName(cart).then(setCart);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cart?.restaurantId]);

  const handlePreview = async () => {
    if (!user || !cart) return;
    if (cart.status === 'awaiting_confirmation' && cart.confirmationId) {
      setCartModal(null);
      await sendMessage('Confirm the order');
      return;
    }
    if (!cart.items.length) return;
    setThinking(true);
    try {
      const refreshed = await refreshCartName(cart);
      const { cart: next, preview, text } = await buildPreview(refreshed, profile);
      const withName = { ...preview, restaurantName: refreshed.restaurantName ?? '' };
      setCart(next);
      setMessages((m) => [...m, { id: `p${Date.now()}`, role: 'assistant', content: text, toolCalls: [], cartPreview: withName, orderId: null, createdAt: new Date().toISOString() }]);
      setCartModal(withName);
    } catch (e) {
      setMessages((m) => [...m, { id: `e${Date.now()}`, role: 'assistant', content: e instanceof Error ? e.message : 'Something went wrong.', toolCalls: [], cartPreview: null, orderId: null, createdAt: new Date().toISOString() }]);
    }
    setThinking(false);
  };

  const handleConfirm = async () => {
    setCartModal(null);
    await sendMessage('Confirm the order');
  };

  const sendMessage = async (textOverride?: string) => {
    const text = (textOverride ?? input).trim();
    if (!text || !user || thinking) return;
    setInput('');
    setNetworkError(false);
    const userMsg: ChatMessage = { id: `u${Date.now()}`, role: 'user', content: text, toolCalls: [], cartPreview: null, orderId: null, createdAt: new Date().toISOString() };
    setMessages((m) => [...m, userMsg]);
    setThinking(true);
    try {
      const convId = await getOrCreateConversation(user.id);
      const currentCart = cartRef.current ?? { restaurantId: null, restaurantName: null, items: [], subtotal: 0, deliveryFee: 0, total: 0, warnings: [], confirmationId: null, confirmationExpiry: null, status: 'open' as const };
      const result = await processMessage(
        user.id,
        text,
        currentCart,
        profile,
        messages.map((msg) => ({ role: msg.role, content: msg.content }))
      );
      const assistantMsg: ChatMessage = {
        id: `a${Date.now()}`, role: 'assistant', content: result.assistantText,
        toolCalls: result.toolCalls, cartPreview: null, orderId: result.placedOrder?.id ?? null,
        createdAt: new Date().toISOString(),
      };
      setMessages((m) => [...m, assistantMsg]);
      if (result.newCart) {
        const named = await refreshCartName(result.newCart);
        setCart(named);
        cartRef.current = named;
      }
      if (result.placedOrder) setOrder(result.placedOrder);
    } catch (e) {
      setNetworkError(true);
      setMessages((m) => [...m, {
        id: `e${Date.now()}`, role: 'assistant',
        content: e instanceof Error ? e.message : 'Connection lost. Please retry.',
        toolCalls: [], cartPreview: null, orderId: null, createdAt: new Date().toISOString(),
      }]);
    }
    setThinking(false);
  };

  const handleClearChat = async () => {
    if (!user) return;
    setMessages([{
      id: 'welcome', role: 'assistant',
      content: "Fresh start! What are you craving today?",
      toolCalls: [], cartPreview: null, orderId: null, createdAt: new Date().toISOString(),
    }]);
    const empty = await clearCart();
    setCart(empty);
    setOrder(null);
  };

  const handleSignOut = async () => {
    await signOut();
  };

  return (
    <div className="h-screen flex flex-col bg-stone-50">
      <header className="bg-white border-b border-stone-200 px-4 sm:px-6 py-3 flex items-center justify-between shrink-0">
        <div className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-xl bg-orange-500 flex items-center justify-center">
            <Sparkles className="w-5 h-5 text-white" />
          </div>
          <div>
            <h1 className="font-bold text-stone-900 leading-tight">Twiggy Genie</h1>
            <p className="text-xs text-stone-400">AI food ordering</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button" onClick={handleClearChat} aria-label="Clear chat"
            className="p-2.5 rounded-lg text-stone-400 hover:text-stone-600 hover:bg-stone-100 transition-colors"
          >
            <Trash2 className="w-5 h-5" />
          </button>
          <button
            type="button" onClick={handleSignOut}
            className="text-sm font-medium text-stone-600 hover:text-stone-900 px-3 py-2 rounded-lg hover:bg-stone-100 transition-colors"
          >
            Sign out
          </button>
          <button
            type="button" onClick={() => setMobileCartOpen(true)}
            className="lg:hidden relative p-2.5 rounded-lg bg-orange-500 text-white" aria-label="Open cart"
          >
            <MessageSquare className="w-5 h-5" />
            {cart && cart.items.length > 0 && (
              <span className="absolute -top-1 -right-1 bg-red-500 text-[10px] font-bold rounded-full w-5 h-5 flex items-center justify-center">
                {cart.items.reduce((s, i) => s + i.quantity, 0)}
              </span>
            )}
          </button>
        </div>
      </header>

      <div className="flex-1 flex overflow-hidden">
        <main className="flex-1 flex flex-col min-w-0">
          <div className="flex-1 overflow-y-auto px-4 sm:px-6 py-6">
            <div className="max-w-2xl mx-auto space-y-4">
              {messages.map((m) => (
                <MessageBubble key={m.id} msg={m} />
              ))}
              {thinking && (
                <div className="flex items-center gap-2 text-stone-400 text-sm pl-11">
                  <Bot className="w-4 h-4" />
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span>Genie is thinking…</span>
                </div>
              )}
              {networkError && (
                <div className="text-center py-2">
                  <button
                    type="button" onClick={() => { setNetworkError(false); }}
                    className="text-sm text-orange-600 font-medium hover:text-orange-700"
                  >
                    Connection lost. Retrying…
                  </button>
                </div>
              )}
              <div ref={bottomRef} />
            </div>
          </div>

          {messages.length <= 1 && !thinking && (
            <div className="px-4 sm:px-6 pb-2 max-w-2xl mx-auto w-full">
              <div className="flex flex-wrap gap-2">
                {SUGGESTIONS.map((s) => (
                  <button
                    key={s} type="button" onClick={() => sendMessage(s)}
                    className="text-sm px-4 py-2 rounded-full border border-stone-300 text-stone-600 hover:border-orange-400 hover:text-orange-600 hover:bg-orange-50 transition-colors"
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className="border-t border-stone-200 bg-white px-4 sm:px-6 py-4 shrink-0">
            <div className="max-w-2xl mx-auto flex gap-2">
              <label htmlFor="chat-input" className="sr-only">Message Genie</label>
              <input
                id="chat-input" type="text" value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => { if (e.key === 'Enter') sendMessage(); }}
                placeholder='e.g. "Something spicy under ₹300"'
                className="flex-1 px-4 py-3 rounded-xl border border-stone-300 focus:outline-none focus:ring-2 focus:ring-orange-400 focus:border-transparent"
              />
              <button
                type="button" onClick={() => sendMessage()} disabled={!input.trim() || thinking}
                className="px-5 py-3 rounded-xl bg-orange-500 hover:bg-orange-600 disabled:opacity-40 text-white font-semibold transition-colors"
              >
                Send
              </button>
            </div>
          </div>
        </main>

        <aside className="hidden lg:block w-80 xl:w-96 shrink-0 border-l border-stone-200 bg-stone-50/50 p-4">
          <div className="h-full bg-white rounded-2xl border border-stone-200 shadow-sm overflow-hidden">
            {cart && (
              <CartPanel
                cart={cart} order={order}
                onClear={async () => { if (user) setCart(await clearCart()); }}
                onViewDetails={handlePreview}
              />
            )}
          </div>
        </aside>
      </div>

      {mobileCartOpen && cart && (
        <div className="lg:hidden fixed inset-0 z-50 flex" role="dialog" aria-modal="true" aria-label="Cart">
          <div className="absolute inset-0 bg-black/40" onClick={() => setMobileCartOpen(false)} />
          <div className="relative ml-auto w-full max-w-sm bg-white h-full flex flex-col shadow-2xl">
            <button
              type="button" onClick={() => setMobileCartOpen(false)} aria-label="Close cart"
              className="absolute top-4 right-4 z-10 p-2 rounded-lg text-stone-400 hover:text-stone-600"
            >
              <X className="w-5 h-5" />
            </button>
            <CartPanel
              cart={cart} order={order}
              onClear={async () => { if (user) setCart(await clearCart()); }}
              onViewDetails={handlePreview}
            />
          </div>
        </div>
      )}

      {cartModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true" aria-label="Order preview">
          <div className="absolute inset-0 bg-black/40" onClick={() => setCartModal(null)} />
          <div className="relative bg-white rounded-2xl shadow-2xl w-full max-w-md p-6">
            <div className="flex items-center justify-between mb-4">
              <h3 className="font-bold text-lg text-stone-900">Order preview</h3>
              <button type="button" onClick={() => setCartModal(null)} aria-label="Close" className="p-2 text-stone-400 hover:text-stone-600 rounded-lg">
                <X className="w-5 h-5" />
              </button>
            </div>
            {cartModal.restaurantName && <p className="text-sm text-stone-500 mb-3">{cartModal.restaurantName}</p>}
            <div className="space-y-1.5 mb-4">
              {cartModal.items.map((i) => (
                <div key={i.dishId} className="flex justify-between text-sm">
                  <span className="text-stone-700">{i.name} × {i.quantity}</span>
                  <span className="text-stone-900 font-medium">{rupees(i.price * i.quantity)}</span>
                </div>
              ))}
              <div className="flex justify-between text-sm text-stone-500 pt-2">
                <span>Subtotal</span><span>{rupees(cartModal.subtotal)}</span>
              </div>
              <div className="flex justify-between text-sm text-stone-500">
                <span>Delivery fee</span><span>{rupees(cartModal.deliveryFee)}</span>
              </div>
              <div className="flex justify-between font-bold text-base pt-2 border-t border-stone-200">
                <span>Total</span><span>{rupees(cartModal.total)}</span>
              </div>
            </div>
            <PreviewCountdown expiry={cart?.confirmationExpiry ?? null} />
            <button
              type="button" onClick={handleConfirm}
              className="w-full mt-3 bg-orange-500 hover:bg-orange-600 text-white font-semibold py-3 rounded-xl transition-colors"
            >
              Confirm order
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

function PreviewCountdown({ expiry }: { expiry: string | null }) {
  const [left, setLeft] = useState(0);
  useEffect(() => {
    if (!expiry) return;
    const tick = () => setLeft(Math.max(0, Math.floor((new Date(expiry).getTime() - Date.now()) / 1000)));
    tick();
    const id = setInterval(tick, 1000);
    return () => clearInterval(id);
  }, [expiry]);
  if (!expiry) return null;
  const mm = Math.floor(left / 60);
  const ss = left % 60;
  return (
    <p className={`text-sm text-center ${left > 0 ? 'text-stone-500' : 'text-red-600 font-medium'}`} aria-live="polite">
      {left > 0 ? <>Order expires in: {mm}:{String(ss).padStart(2, '0')}</> : 'Confirmation expired — preview again from chat.'}
    </p>
  );
}

function MessageBubble({ msg }: { msg: ChatMessage }) {
  const isUser = msg.role === 'user';
  return (
    <div className={`flex gap-3 ${isUser ? 'flex-row-reverse' : ''}`}>
      <div className={`w-8 h-8 rounded-lg flex items-center justify-center shrink-0 ${isUser ? 'bg-stone-200' : 'bg-orange-500'}`}>
        {isUser ? <User className="w-4 h-4 text-stone-600" /> : <Bot className="w-4 h-4 text-white" />}
      </div>
      <div className={`max-w-[80%] space-y-2 ${isUser ? 'items-end' : ''}`}>
        <div className={`rounded-2xl px-4 py-3 text-[15px] leading-relaxed ${
          isUser ? 'bg-orange-500 text-white rounded-tr-sm' : 'bg-white border border-stone-200 text-stone-800 rounded-tl-sm shadow-sm'
        }`}>
          {msg.content}
        </div>
        {msg.toolCalls.map((tc, i) => (
          <ToolCallCard key={i} tc={tc} />
        ))}
      </div>
    </div>
  );
}

function ToolCallCard({ tc }: { tc: ToolCall }) {
  const [open, setOpen] = useState(false);
  const done = !!tc.result;
  return (
    <div className="rounded-xl border border-stone-200 bg-stone-50 text-sm overflow-hidden">
      <button
        type="button" onClick={() => setOpen((o) => !o)}
        className="w-full flex items-center gap-2 px-3.5 py-2.5 text-left hover:bg-stone-100 transition-colors"
        aria-expanded={open}
      >
        {done ? <CheckCircle2 className="w-4 h-4 text-green-600 shrink-0" /> : <Wrench className="w-4 h-4 text-stone-400 shrink-0 animate-pulse" />}
        <span className="text-stone-700 flex-1">
          {done ? tc.result : `Running ${tc.tool.replace(/_/g, ' ')}…`}
        </span>
      </button>
      {open && (
        <div className="px-3.5 pb-3 pt-1 border-t border-stone-200 font-mono text-xs text-stone-500">
          <p className="text-stone-400">{tc.tool}</p>
          <pre className="whitespace-pre-wrap">{JSON.stringify(tc.params, null, 2)}</pre>
        </div>
      )}
    </div>
  );
}
