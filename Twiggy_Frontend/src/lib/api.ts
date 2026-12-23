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

  // ============= Genie AI Chat Endpoint =============

  async chat(payload: {
    message: string;
    history: Array<{ role: 'user' | 'assistant'; content: string }>;
    pending_confirmation_id?: string | null;
    high_value_pending?: boolean;
  }) {
    return this.request('/api/chat', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }
}

export const apiClient = new ApiClient();
