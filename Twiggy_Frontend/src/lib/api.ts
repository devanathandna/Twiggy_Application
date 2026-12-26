/**
 * Backend API Client for Twiggy Genie
 * Replaces Supabase client - all data comes from FastAPI backend
 */

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

class ApiClient {
  private token: string | null = null;

  constructor() {
    // Load token from localStorage
    this.token = localStorage.getItem('twiggy_auth_token');
  }

  setToken(token: string | null) {
    this.token = token;
    if (token) {
      localStorage.setItem('twiggy_auth_token', token);
    } else {
      localStorage.removeItem('twiggy_auth_token');
    }
  }

  getToken() {
    return this.token;
  }

  private async request(endpoint: string, options: RequestInit = {}) {
    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
      ...(options.headers as Record<string, string> | undefined),
    };

    if (this.token && !endpoint.includes('/api/eval/token')) {
      headers['Authorization'] = `Bearer ${this.token}`;
    }

    const response = await fetch(`${API_BASE_URL}${endpoint}`, {
      ...options,
      headers,
    });

    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.message || 'Request failed');
    }

    return data;
  }

  async health() {
    const response = await fetch(`${API_BASE_URL}/health`);
    if (!response.ok) throw new Error('Backend unreachable');
    return response.json();
  }

  // ============= Auth Endpoints =============

  async signUp(email: string, password: string) {
    const data = await this.request('/api/auth/signup', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    });
    this.setToken(data.token);
    return data;
  }

  async signIn(email: string, password: string) {
    const data = await this.request('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    });
    this.setToken(data.token);
    return data;
  }

  async googleSignIn(credential: string) {
    const data = await this.request('/api/auth/google', {
      method: 'POST',
      body: JSON.stringify({ credential }),
    });
    this.setToken(data.token);
    return data;
  }

  async signOut() {
    this.setToken(null);
  }

  async getProfile() {
    return this.request('/api/auth/profile');
  }

  async updateProfile(profile: {
    diet: string;
    city: string;
    allergens: string[];
    budget?: number;
    address?: string;
    lat?: number;
    lng?: number;
  }) {
    return this.request('/api/auth/profile', {
      method: 'PUT',
      body: JSON.stringify(profile),
    });
  }

  // ============= Search & Menu Endpoints =============

  async searchRestaurants(params: {
    cuisine?: string;
    veg?: boolean;
    max_dish_price?: number;
    min_rating?: number;
    max_eta?: number;
    min_spice?: number;
    max_spice?: number;
    query?: string;
  }) {
    const queryString = new URLSearchParams(
      Object.entries(params)
        .filter(([, v]) => v !== undefined && v !== null)
        .map(([k, v]) => [k, String(v)])
    ).toString();
    return this.request(`/api/restaurants/search?${queryString}`);
  }

  async getMenu(restaurantId: string) {
    return this.request(`/api/restaurants/${restaurantId}/menu`);
  }

  // ============= Cart Endpoints =============

  async addToCart(dishId: string, quantity: number, mode: 'add' | 'set' = 'add', replaceCart = false) {
    return this.request('/api/cart/add', {
      method: 'POST',
      body: JSON.stringify({ dish_id: dishId, quantity, mode, replace_cart: replaceCart }),
    });
  }

  async getCart() {
    return this.request('/api/cart');
  }

  async clearCart() {
    return this.request('/api/cart/clear', {
      method: 'POST',
    });
  }

  // ============= Order Endpoints =============

  async previewOrder() {
    return this.request('/api/orders/preview', {
      method: 'POST',
    });
  }

  async placeOrder(confirmationId: string, highValueConfirmed = false) {
    return this.request('/api/orders/place', {
      method: 'POST',
      body: JSON.stringify({ confirmation_id: confirmationId, high_value_confirmed: highValueConfirmed }),
    });
  }

  async getOrders() {
    return this.request('/api/orders');
  }

  async getOrder(orderId: string) {
    return this.request(`/api/orders/${orderId}`);
  }

  async cancelOrder(orderId: string) {
    return this.request(`/api/orders/${orderId}/cancel`, {
      method: 'POST',
    });
  }

  async streamOrderEvents(
    orderId: string,
    handlers: {
      onOrder?: (order: any) => void;
      onDone?: (status: string) => void;
      onError?: (message: string) => void;
    },
    signal?: AbortSignal
  ) {
    const headers: Record<string, string> = { 'Content-Type': 'application/json' };
    if (this.token) headers['Authorization'] = `Bearer ${this.token}`;

    const response = await fetch(`${API_BASE_URL}/api/orders/${orderId}/events`, {
      headers,
      signal,
    });

    if (!response.ok) {
      let message = 'Order stream failed';
      try {
        const data = await response.json();
        message = data.message || data.error || message;
      } catch {
        // keep default message
      }
      handlers.onError?.(message);
      return;
    }
    if (!response.body) {
      handlers.onError?.('Order stream unavailable');
      return;
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    let finished = false;

    while (!finished) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split('\n\n');
      buffer = blocks.pop() || '';

      for (const block of blocks) {
        let event = 'message';
        let data = '';
        for (const line of block.split('\n')) {
          if (line.startsWith('event:')) event = line.slice(6).trim();
          else if (line.startsWith('data:')) data += line.slice(5).trimStart();
        }
        if (!data) continue;
        try {
          const parsed = JSON.parse(data);
          if (event === 'order_update' && parsed.order) handlers.onOrder?.(parsed.order);
          else if (event === 'done') {
            finished = true;
            handlers.onDone?.(parsed.status || '');
          } else if (event === 'error') {
            handlers.onError?.(parsed.message || parsed.error || 'Order stream error');
          }
        } catch {
          // ignore malformed SSE payloads
        }
      }
    }
  }

  // ============= Genie AI Chat Endpoint =============

  async chat(payload: {
    message: string;
    history: Array<{ role: 'user' | 'assistant'; content: string }>;
    pending_confirmation_id?: string | null;
    high_value_pending?: boolean;
    high_value_acked?: boolean;
  }) {
    return this.request('/api/chat', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  // ============= Group Orders =============

  async createGroup(restaurantId?: string | null) {
    return this.request('/api/groups', {
      method: 'POST',
      body: JSON.stringify({ restaurant_id: restaurantId ?? null }),
    });
  }

  async getGroup(token: string) {
    const headers: Record<string, string> = {};
    if (this.token) headers['Authorization'] = `Bearer ${this.token}`;
    const response = await fetch(`${API_BASE_URL}/api/groups/${token}`, { headers });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.message || 'Group order not found');
    return data.group;
  }

  async setGroupRestaurant(token: string, restaurantId: string | null) {
    return this.request(`/api/groups/${token}/restaurant`, {
      method: 'POST',
      body: JSON.stringify({ restaurant_id: restaurantId }),
    });
  }

  async addGroupItem(token: string, dishId: string, quantity: number, mode: 'add' | 'set' = 'add') {
    return this.request(`/api/groups/${token}/items`, {
      method: 'POST',
      body: JSON.stringify({ dish_id: dishId, quantity, mode }),
    });
  }

  async checkoutGroup(token: string, confirmHighValue = false, confirmBudget = false) {
    return this.request(`/api/groups/${token}/checkout`, {
      method: 'POST',
      body: JSON.stringify({ confirm_high_value: confirmHighValue, confirm_budget: confirmBudget }),
    });
  }

  async cancelGroup(token: string) {
    return this.request(`/api/groups/${token}/cancel`, { method: 'POST' });
  }

  async transcribeAudio(blob: Blob, filename = 'audio.webm') {
    const form = new FormData();
    form.append('file', blob, filename);
    const headers: Record<string, string> = {};
    if (this.token) headers['Authorization'] = `Bearer ${this.token}`;
    const response = await fetch(`${API_BASE_URL}/api/voice/transcribe`, {
      method: 'POST',
      headers,
      body: form,
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.message || 'Transcription failed');
    return (data.text || '') as string;
  }

  async chatStream(
    payload: {
      message: string;
      history: Array<{ role: 'user' | 'assistant'; content: string }>;
      pending_confirmation_id?: string | null;
      high_value_pending?: boolean;
      high_value_acked?: boolean;
    },
    handlers: {
      onToolStart?: (tool: string, params: Record<string, unknown>) => void;
      onToolDone?: (entry: any) => void;
      onDone?: (result: any) => void;
      onError?: (message: string) => void;
    },
    signal?: AbortSignal
  ) {
    const headers: Record<string, string> = { 'Content-Type': 'application/json' };
    if (this.token) headers['Authorization'] = `Bearer ${this.token}`;

    const response = await fetch(`${API_BASE_URL}/api/chat/stream`, {
      method: 'POST',
      headers,
      body: JSON.stringify(payload),
      signal,
    });

    if (!response.ok) {
      let message = 'Chat stream failed';
      try {
        const data = await response.json();
        message = data.message || data.error || message;
      } catch {
        // keep default message
      }
      handlers.onError?.(message);
      return;
    }
    if (!response.body) {
      handlers.onError?.('Chat stream unavailable');
      return;
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    let finished = false;

    while (!finished) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split('\n\n');
      buffer = blocks.pop() || '';

      for (const block of blocks) {
        let event = 'message';
        let data = '';
        for (const line of block.split('\n')) {
          if (line.startsWith('event:')) event = line.slice(6).trim();
          else if (line.startsWith('data:')) data += line.slice(5).trimStart();
        }
        if (!data) continue;
        try {
          const parsed = JSON.parse(data);
          if (event === 'tool_call_start') handlers.onToolStart?.(parsed.tool, parsed.params || {});
          else if (event === 'tool_call_done') handlers.onToolDone?.(parsed);
          else if (event === 'done') {
            finished = true;
            handlers.onDone?.(parsed);
          } else if (event === 'error') {
            handlers.onError?.(parsed.message || parsed.error || 'Chat stream error');
          }
        } catch {
          // ignore malformed SSE payloads
        }
      }
    }
  }
}

export const apiClient = new ApiClient();
