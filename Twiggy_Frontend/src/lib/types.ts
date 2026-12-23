export type Role = 'user' | 'assistant';

export interface ToolCall {
  tool: string;
  params: Record<string, unknown>;
  result?: string;
}

export interface CartItem {
  dishId: string;
  name: string;
  price: number;
  quantity: number;
  isVeg: boolean;
  spiceLevel: number;
  allergens: string[];
}

export interface CartWarning {
  type: 'allergen' | 'diet';
  message: string;
}

export interface CartState {
  restaurantId: string | null;
  restaurantName: string | null;
  items: CartItem[];
  subtotal: number;
  deliveryFee: number;
  total: number;
  warnings: CartWarning[];
  confirmationId: string | null;
  confirmationExpiry: string | null;
  status: 'open' | 'awaiting_confirmation' | 'ordered' | 'cancelled';
}

export interface CartPreview {
  restaurantId: string;
  restaurantName: string;
  items: CartItem[];
  subtotal: number;
  deliveryFee: number;
  total: number;
}

export interface Profile {
  diet: string;
  city: string;
  allergens: string[];
  budget: number | null;
  address: string;
}

export type OrderStatus =
  | 'PLACED'
  | 'ACCEPTED'
  | 'PREPARING'
  | 'OUT_FOR_DELIVERY'
  | 'DELIVERED'
  | 'CANCELLED';

export interface Order {
  id: string;
  restaurantName: string;
  items: CartItem[];
  subtotal: number;
  deliveryFee: number;
  total: number;
  address: string;
  status: OrderStatus;
  eta: string | null;
  statusUpdatedAt: string;
  createdAt: string;
}

export interface ChatMessage {
  id: string;
  role: Role;
  content: string;
  toolCalls: ToolCall[];
  cartPreview: CartPreview | null;
  orderId: string | null;
  createdAt: string;
}
