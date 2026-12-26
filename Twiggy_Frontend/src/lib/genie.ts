/**
 * Twiggy Genie AI Logic - Refactored to use Backend API
 * All data flows through backend, no direct Supabase calls
 */
import { apiClient } from './api';
import type { CartItem, CartPreview, CartState, ChatMessage, Order, Profile, ToolCall } from './types';

// In-memory message storage (replace with backend endpoints in Phase 2)
const messageStore: Record<string, ChatMessage[]> = {};

const DIET_ALIASES: Record<string, string> = {
  veg: 'vegetarian',
  vegetarian: 'vegetarian',
  jain: 'jain',
  eggetarian: 'eggetarian',
  egg: 'eggetarian',
  'non-veg': 'non-vegetarian',
  'non veg': 'non-vegetarian',
  nonveg: 'non-vegetarian',
  'non-vegetarian': 'non-vegetarian',
};

const DISH_KEYWORDS: Record<string, string[]> = {
  'paneer tikka': ['paneer tikka'],
  'paneer butter masala': ['paneer butter masala'],
  'butter chicken': ['butter chicken'],
  'dal makhani': ['dal makhani', 'daal makhani'],
  biryani: ['biryani'],
  dosa: ['dosa'],
  idli: ['idli'],
  naan: ['naan'],
  noodles: ['noodles', 'hakka'],
  pasta: ['pasta', 'alfredo'],
  coffee: ['coffee'],
  curry: ['curry'],
  paneer: ['paneer'],
  chicken: ['chicken'],
  prawn: ['prawn', 'shrimp'],
  fish: ['fish'],
  mutton: ['mutton', 'goat', 'lamb'],
  falafel: ['falafel'],
  halloumi: ['halloumi', 'paneer bowl'],
  thali: ['thali'],
  kulcha: ['kulcha', 'bhature', 'paratha'],
  kebab: ['kebab', 'seekh'],
  dessert: ['meetha', 'dessert', 'sweet'],
};

function norm(s: string) {
  return s.toLowerCase().trim();
}

function dishMatches(dishName: string, query: string): boolean {
  const dn = norm(dishName);
  const q = norm(query);
  if (dn.includes(q)) return true;
  for (const [key, words] of Object.entries(DISH_KEYWORDS)) {
    if (words.some((w) => dn.includes(w)) && words.some((w) => q.includes(w))) return true;
  }
  return false;
}

// Cache for catalog to reduce API calls
let catalogCache: {
  restaurants: Record<string, any>;
  dishes: Record<string, any>;
  timestamp: number;
} | null = null;
const CATALOG_CACHE_TTL = 5 * 60 * 1000; // 5 minutes

async function fetchCatalog(): Promise<{
  restaurants: Record<string, { id: string; name: string; city: string; cuisines: string[]; rating: number; deliveryMinutes: number; isVeg: boolean }>;
  dishes: Record<string, { id: string; restaurantId: string; name: string; price: number; isVeg: boolean; spiceLevel: number; allergens: string[] }>;
}> {
  // Check cache
  if (catalogCache && Date.now() - catalogCache.timestamp < CATALOG_CACHE_TTL) {
    return { restaurants: catalogCache.restaurants, dishes: catalogCache.dishes };
  }

  // Fetch from backend - search with no filters returns all
  const { restaurants } = await apiClient.searchRestaurants({});
  
  const restaurantsMap: Record<string, any> = {};
  const dishesMap: Record<string, any> = {};
  
  for (const r of restaurants) {
    restaurantsMap[r.id] = {
      id: r.id,
      name: r.name,
      city: r.city,
      cuisines: r.cuisine ? r.cuisine.split(',').map((c: string) => c.trim()) : [],
      rating: r.rating,
      deliveryMinutes: r.eta_minutes || 30,
      isVeg: r.is_veg || false,
    };
    
    // Fetch menu for each restaurant to get all dishes
    const { dishes } = await apiClient.getMenu(r.id);
    for (const d of dishes) {
      dishesMap[d.id] = {
        id: d.id,
        restaurantId: r.id,
        name: d.name,
        price: d.price,
        isVeg: d.veg_type === 'veg',
        spiceLevel: d.spice_level || 0,
        allergens: d.allergens || [],
      };
    }
  }
  
  catalogCache = {
    restaurants: restaurantsMap,
    dishes: dishesMap,
    timestamp: Date.now(),
  };
  
  return { restaurants: restaurantsMap, dishes: dishesMap };
}

function buildWarnings(items: CartItem[], profile: Profile | null): CartState['warnings'] {
  const warnings: CartState['warnings'] = [];
  if (!profile) return warnings;
  const allergens = profile.allergens ?? [];
  for (const item of items) {
    for (const al of item.allergens ?? []) {
      if (allergens.includes(al)) {
        warnings.push({ type: 'allergen', message: `${item.name} contains ${al} (your allergen)` });
      }
    }
    const diet = profile.diet;
    if (diet === 'vegetarian' && !item.isVeg) {
      warnings.push({ type: 'diet', message: `${item.name} is non-veg (you prefer veg)` });
    }
    if (diet === 'jain' && !item.isVeg) {
      warnings.push({ type: 'diet', message: `${item.name} is non-veg (you follow Jain)` });
    }
  }
  return warnings;
}

function computeTotals(items: CartItem[]) {
  const subtotal = items.reduce((s, i) => s + i.price * i.quantity, 0);
  const deliveryFee = items.length ? 20 : 0;
  return { subtotal, deliveryFee, total: subtotal + deliveryFee };
}

export async function loadCart(): Promise<CartState | null> {
  try {
    const { cart } = await apiClient.getCart();
    if (!cart || !cart.items) return null;
    
    return {
      restaurantId: cart.restaurant_id || null,
      restaurantName: null,
      items: (cart.items || []).map((item: any) => ({
        dishId: item.dish_id,
        name: item.name,
        price: item.price,
        quantity: item.quantity,
        isVeg: item.veg_type === 'veg',
        spiceLevel: item.spice_level || 0,
        allergens: item.allergens || [],
      })),
      subtotal: cart.subtotal || 0,
      deliveryFee: cart.delivery_fee || 0,
      total: cart.total || 0,
      warnings: [],
      confirmationId: null,
      confirmationExpiry: null,
      status: 'open',
    };
  } catch (error) {
    return null;
  }
}

export async function saveCart(cart: CartState): Promise<void> {
  // Backend manages cart through add/clear operations
  // This is now a no-op since cart state is managed by backend
}

export async function clearCart(): Promise<CartState> {
  await apiClient.clearCart();
  return {
    restaurantId: null,
    restaurantName: null,
    items: [],
    subtotal: 0,
    deliveryFee: 0,
    total: 0,
    warnings: [],
    confirmationId: null,
    confirmationExpiry: null,
    status: 'open',
  };
}

export async function getOrCreateConversation(userId: string): Promise<string> {
  // For now, use userId as conversation ID
  // In Phase 2, add backend endpoints for conversations
  return userId;
}

export async function loadMessages(conversationId: string): Promise<ChatMessage[]> {
  // Load from memory store (replace with backend in Phase 2)
  return messageStore[conversationId] || [];
}

async function insertMessages(conversationId: string, msgs: Array<Omit<ChatMessage, 'id' | 'createdAt'>>) {
  // Save to memory store (replace with backend in Phase 2)
  if (!msgs.length) return;
  
  const existingMessages = messageStore[conversationId] || [];
  const newMessages = msgs.map((m) => ({
    ...m,
    id: `msg_${Date.now()}_${Math.random().toString(36).slice(2)}`,
    createdAt: new Date().toISOString(),
  }));
  
  messageStore[conversationId] = [...existingMessages, ...newMessages];
}

export function mapApiOrder(o: any): Order {
  return {
    id: o.id,
    restaurantName: o.restaurant_name || '',
    items: (o.items || []).map((item: any) => ({
      dishId: item.dish_id,
      name: item.name,
      price: item.price,
      quantity: item.quantity,
      isVeg: item.veg_type === 'veg',
      spiceLevel: item.spice_level || 0,
      allergens: item.allergens || [],
    })),
    subtotal: o.subtotal || 0,
    deliveryFee: o.delivery_fee || 0,
    total: o.total || 0,
    address: o.address || '',
    status: o.status as Order['status'],
    eta: o.eta || null,
    statusUpdatedAt: o.status_updated_at || '',
    createdAt: o.placed_at || o.created_at || '',
  };
}

export async function loadOrders(): Promise<Order[]> {
  try {
    const { orders } = await apiClient.getOrders();
    return (orders || []).map(mapApiOrder);
  } catch (error) {
    return [];
  }
}

export async function loadProfile(): Promise<Profile | null> {
  try {
    const { profile } = await apiClient.getProfile();
    if (!profile) return null;
    
    return {
      diet: profile.diet || 'vegetarian',
      city: profile.city || 'Bengaluru',
      allergens: profile.allergens || [],
      budget: profile.budget || null,
      address: profile.address || '',
    };
  } catch (error) {
    return null;
  }
}

export async function saveProfile(profile: Profile, onboarded: boolean): Promise<void> {
  await apiClient.updateProfile({
    diet: profile.diet,
    city: profile.city,
    allergens: profile.allergens,
    budget: profile.budget || undefined,
    address: profile.address || undefined,
  });
}

async function createOrder(cart: CartState, profile: Profile | null, confirmationId: string): Promise<Order> {
  const { order } = await apiClient.placeOrder(confirmationId, cart.total > 2000);
  
  return {
    id: order.id,
    restaurantName: order.restaurant_name,
    items: (order.items || []).map((item: any) => ({
      dishId: item.dish_id,
      name: item.name,
      price: item.price,
      quantity: item.quantity,
      isVeg: item.veg_type === 'veg',
      spiceLevel: item.spice_level || 0,
      allergens: item.allergens || [],
    })),
    subtotal: order.subtotal,
    deliveryFee: order.delivery_fee,
    total: order.total,
    address: order.address,
    status: order.status,
    eta: order.eta,
    statusUpdatedAt: order.status_updated_at,
    createdAt: order.placed_at || order.created_at,
  };
}

export interface GenieResult {
  assistantText: string;
  toolCalls: ToolCall[];
  cartPreview: CartPreview | null;
  newCart: CartState | null;
  placedOrder: Order | null;
}

function matchRestaurant(
  city: string | null,
  catalog: Awaited<ReturnType<typeof fetchCatalog>>['restaurants'],
  vegOnly: boolean,
  cuisine?: string
) {
  const candidates = Object.values(catalog).filter((r) => {
    if (city && norm(r.city) !== norm(city)) return false;
    if (vegOnly && !r.isVeg) return false;
    if (cuisine && !r.cuisines.some((c) => norm(c).includes(norm(cuisine)))) return false;
    return true;
  });
  return candidates.sort((a, b) => b.rating - a.rating);
}

let pendingHighValue = false;
let pendingHighValueAcked = false;

export async function processMessage(
  _userId: string,
  text: string,
  cart: CartState,
  _profile: Profile | null,
  history: Array<{ role: 'user' | 'assistant'; content: string }> = [],
  handlers?: {
    onToolStart?: (tool: string, params: Record<string, unknown>) => void;
    onToolDone?: (entry: any) => void;
  }
): Promise<GenieResult> {
  const payload = {
    message: text,
    history,
    pending_confirmation_id: cart.confirmationId,
    high_value_pending: pendingHighValue,
    high_value_acked: pendingHighValueAcked,
  };

  let response: any = null;
  if (handlers) {
    response = await new Promise((resolve, reject) => {
      apiClient.chatStream(payload, {
        onToolStart: handlers.onToolStart,
        onToolDone: handlers.onToolDone,
        onDone: (result) => resolve(result),
        onError: (message) => reject(new Error(message)),
      }).catch(reject);
    });
    if (!response) throw new Error('No response from Genie');
  } else {
    response = await apiClient.chat(payload);
  }

  pendingHighValue = Boolean(response.high_value_pending);
  pendingHighValueAcked = pendingHighValue ? Boolean(response.high_value_acked) : false;

  const rawCart = response.cart || { items: [], subtotal: 0, delivery_fee: 0, total: 0, restaurant_id: null };
  const newCart: CartState = {
    restaurantId: rawCart.restaurant_id ?? null,
    restaurantName: rawCart.restaurant_id === cart.restaurantId ? cart.restaurantName : null,
    items: (rawCart.items || []).map((item: any) => ({
      dishId: item.dish_id,
      name: item.name,
      price: item.price,
      quantity: item.quantity,
      isVeg: item.veg_type === 'veg',
      spiceLevel: item.spice_level || 0,
      allergens: item.allergens || [],
    })),
    subtotal: rawCart.subtotal || 0,
    deliveryFee: rawCart.delivery_fee || 0,
    total: rawCart.total || 0,
    warnings: [],
    confirmationId: response.pending_confirmation_id ?? null,
    confirmationExpiry: response.cart_preview?.expiry ?? (response.pending_confirmation_id ? cart.confirmationExpiry : null),
    status: response.pending_confirmation_id ? 'awaiting_confirmation' : 'open',
  };

  let placedOrder: Order | null = null;
  if (response.order) {
    const o = response.order;
    placedOrder = {
      id: o.id,
      restaurantName: o.restaurant_name,
      items: (o.items || []).map((item: any) => ({
        dishId: item.dish_id,
        name: item.name,
        price: item.price,
        quantity: item.quantity,
        isVeg: item.veg_type === 'veg',
        spiceLevel: item.spice_level || 0,
        allergens: item.allergens || [],
      })),
      subtotal: o.subtotal,
      deliveryFee: o.delivery_fee,
      total: o.total,
      address: o.address,
      status: o.status,
      eta: o.eta,
      statusUpdatedAt: o.status_updated_at || o.placed_at || new Date().toISOString(),
      createdAt: o.created_at || o.placed_at || new Date().toISOString(),
    };
  }

  let cartPreview: CartPreview | null = null;
  if (response.cart_preview) {
    cartPreview = {
      restaurantId: newCart.restaurantId ?? '',
      restaurantName: newCart.restaurantName ?? '',
      items: newCart.items,
      subtotal: newCart.subtotal,
      deliveryFee: newCart.deliveryFee,
      total: newCart.total,
    };
  }

  const toolCalls: ToolCall[] = (response.tool_calls || []).map((tc: any) => ({
    tool: tc.tool,
    params: tc.params || {},
    result: tc.result || '',
  }));

  return {
    assistantText: response.reply || "I'm ready to help you order!",
    toolCalls,
    cartPreview,
    newCart,
    placedOrder,
  };
}

export async function buildPreview(cart: CartState, profile: Profile | null): Promise<{
  cart: CartState;
  preview: CartPreview;
  text: string;
}> {
  if (!cart.items.length) {
    throw new Error('Your cart is empty. Order something first!');
  }
  
  const { confirmation_id, expiry, requires_second_confirmation } = await apiClient.previewOrder();
  pendingHighValue = requires_second_confirmation;
  
  const next: CartState = {
    ...cart,
    status: 'awaiting_confirmation',
    confirmationId: confirmation_id,
    confirmationExpiry: expiry,
  };
  
  const preview: CartPreview = {
    restaurantId: cart.restaurantId ?? '',
    restaurantName: cart.restaurantName || '',
    items: cart.items,
    subtotal: cart.subtotal,
    deliveryFee: cart.deliveryFee,
    total: cart.total,
  };
  
  const text = `Here's your order preview (₹${cart.total}${
    cart.restaurantName ? ` from ${cart.restaurantName}` : ''
  }). ${requires_second_confirmation ? '⚠️ High value order! ' : ''}Confirm within 10 minutes to place it.`;
  
  return { cart: next, preview, text };
}
