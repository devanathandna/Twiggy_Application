# Twiggy Genie Frontend - Build Prompt for Lovable/Bolt

## Project Overview
You are building **Genie**, the frontend web app for Twiggy food delivery platform. Users order food through natural-language conversation with an AI agent. The app has two main flows: authentication/onboarding, and the chat-based ordering experience with a live cart panel.

---

## Design & Layout Philosophy

**Simple, minimal, conversational:**
- Clean, spacious interface focused on the chat
- Live cart panel on the right (mobile: collapsible)
- No complex forms; use progressive questions instead
- Real-time updates as items are added to cart
- Indian food ordering context (Twiggy has 120 restaurants, 3,000 dishes)

---

## Feature Set

### 1. Authentication & Onboarding (Screens)

#### 1.1 Sign Up / Log In Screen
- Email input field
- Password input field (show/hide toggle)
- "Sign up" and "Log in" toggle
- **Future placeholder:** "Sign in with Google" button (UI only, not implemented yet)
- Validation: email format, password min 6 chars
- Error display for invalid credentials

#### 1.2 Onboarding (Question by Question Flow)
**After first sign-up, before accessing chat:**

Show questions sequentially (one per screen, not a form). Each question:
- Large, clear text
- Multiple choice buttons or input field
- "Next" button (enabled only after selection)
- Progress bar showing 1/5, 2/5, etc.

**Questions (in order):**

1. **"What's your preferred diet?"**
   - Buttons: Vegetarian | Jain | Eggetarian | Non-vegetarian
   - Saves to: \diet\

2. **"Where do you usually order from?"** (City selection)
   - Dropdown or buttons: Bangalore | Chennai | Delhi | Hyderabad | Mumbai | Pune
   - Saves to: \city\

3. **"Do you have any food allergies or preferences we should know?"**
   - Multiple-select checkboxes (or tags): Peanuts | Dairy | Gluten | Shellfish | Sesame | Soy | Tree nuts | None
   - Saves to: \llergens\ (array)
   - Allow custom input box at bottom for other allergens

4. **"What's your typical order budget?"**
   - Input number field: ₹___
   - Or quick buttons: ₹200 | ₹500 | ₹1000 | ₹2000+
   - Saves to: \udget\

5. **"What's your delivery address?"**
   - Text input: Street address, area, landmark
   - Saves to: \ddress\

**On completion:**
- Show summary: "Great! We'll remember your preferences: Veg, Bangalore, No peanuts, ₹500 budget, [address]"
- Button: "Let's order!"
- Redirect to chat screen
- Store preferences in localStorage (and POST to backend via \/api/auth/profile\)

---

### 2. Main Chat Screen (Genie Agent)

#### 2.1 Layout
\\\
┌─────────────────────────────────────────────────────────────┐
│  Twiggy Genie                                    Cart (n)    │
├─────────────────────────────────────────────────────────────┤
│                                                 ┌──────────┐ │
│  Chat messages here                             │  CART    │ │
│  User: "Something spicy under ₹300"            │          │ │
│  Genie: *thinking...*                          │ Item 1   │ │
│  Genie: "I found 3 options at Meghana's..."   │ Item 2   │ │
│  Genie: (shows tool call: search_restaurants)  │          │ │
│                                                 │ Total: ₹X│ │
│  User: "Make it two"                           └──────────┘ │
│  Genie: "Done! 2x added"                                     │
│                                                              │
├─────────────────────────────────────────────────────────────┤
│  [Message input box...] [Send] [Clear chat]                 │
└─────────────────────────────────────────────────────────────┘
\\\

#### 2.2 Chat Features
- **User messages:** Plain text input, send on Enter or button click
- **Genie responses:** Stream text in real-time
- **Tool calls:** Display as cards while executing:
  \\\
  🔧 Searching restaurants...
  cuisine: "Indian", veg: true, max_price: 300
  \\\
  After result:
  \\\
  ✓ Found 3 restaurants (Meghana's, Karavali, Olive Beach)
  \\\
- **Preview before ordering:** When agent shows a cart preview, display:
  \\\
  📋 ORDER PREVIEW
  Paneer Tikka x2 ........... ₹400
  Garlic Naan x1 ............ ₹80
  Subtotal .................. ₹480
  Delivery fee .............. ₹20
  ─────────────────────────
  Total ..................... ₹500
  
  Order expires in: 9:45 ✓ Confirm order
  \\\
- **Multi-turn support:** User can say "make it two", "swap the paneer for paneer butter masala", etc. Chat remembers context.

#### 2.3 Live Cart Panel
- **Right sidebar (or mobile: collapsed/expandable)**
- **Displays:**
  - Restaurant name (once selected)
  - List of items with quantity and price
  - Subtotal, delivery fee (if available), total
  - **Warnings** (if any): 
    - 🚫 Allergen warning: "This dish contains peanuts (your allergen)"
    - 🚫 Diet warning: "This is non-veg (you prefer veg)"
  - Buttons: "View cart details" (expand), "Clear cart", "Checkout"
- **Updates in real-time** as agent adds/modifies items
- **Shows confirmation status:** 
  - Waiting for confirmation → "Awaiting your confirmation..."
  - Confirmed → "✓ Ready to place order"
  - Placed → "✓ Order placed! Tracking info below..."

#### 2.4 Order Tracking (After Placement)
- If chat shows order placed: shift to tracking view
- Display order ID, restaurant name, current status
- Status bar: PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED
- Estimated arrival time (updates based on status)
- "Cancel order" button (if status is PLACED or ACCEPTED)

---

## API Endpoints (Backend)

**Base URL:** \https://your-domain.vercel.app\ (or localhost:3000 for dev)

### Authentication

**POST /api/auth/signup**
\\\json
{
  "email": "user@example.com",
  "password": "securepass123"
}
\\\
Response:
\\\json
{
  "success": true,
  "user": { "id": "user_123", "email": "user@example.com" },
  "token": "jwt_token_here"
}
\\\

**POST /api/auth/login**
\\\json
{
  "email": "user@example.com",
  "password": "securepass123"
}
\\\
Response:
\\\json
{
  "success": true,
  "user": { "id": "user_123", "email": "user@example.com" },
  "token": "jwt_token_here"
}
\\\

### Profile & Onboarding

**POST /api/auth/profile**
(Requires JWT in Authorization header: \Bearer <token>\)
\\\json
{
  "diet": "veg",
  "city": "Bangalore",
  "allergens": ["peanuts", "shellfish"],
  "budget": 500,
  "address": "123 Main St, Bangalore"
}
\\\
Response:
\\\json
{
  "success": true,
  "profile": { "diet": "veg", "city": "Bangalore", "allergens": [...], "budget": 500, "address": "..." }
}
\\\

**GET /api/auth/profile**
(Requires JWT)
Response:
\\\json
{
  "profile": { "diet": "veg", "city": "Bangalore", "allergens": [...], "budget": 500, "address": "..." }
}
\\\

### Genie Chat API

**POST /api/chat/message**
(Requires JWT in Authorization header)
\\\json
{
  "message": "Something spicy under ₹300 in 30 minutes, no peanuts, vegetarian",
  "conversationId": "conv_123" (optional; create new if omitted)
}
\\\
Response (streaming):
\\\json
{
  "conversationId": "conv_123",
  "assistantMessage": "I'll help you find something spicy...",
  "toolCalls": [
    {
      "tool": "search_restaurants",
      "params": { "cuisine": "indian", "veg": true, "max_price": 300 },
      "result": { "restaurants": [...] }
    }
  ],
  "cartState": {
    "items": [...],
    "total": 480,
    "confirmationId": "conf_abc123",
    "confirmationExpiry": "2026-12-21T10:15:00Z"
  }
}
\\\

### Cart Management

**GET /api/cart**
(Requires JWT)
Response:
\\\json
{
  "restaurantId": "rest_123",
  "items": [
    { "dishId": "dish_1", "name": "Paneer Tikka", "quantity": 2, "price": 200 }
  ],
  "subtotal": 400,
  "deliveryFee": 20,
  "total": 420,
  "warnings": [
    { "type": "allergen", "message": "Contains peanuts (your allergen)" }
  ]
}
\\\

**POST /api/cart/clear**
(Requires JWT)
Response: \{ "success": true }\

### Orders

**GET /api/orders**
(Requires JWT, returns user's past orders)
Response:
\\\json
{
  "orders": [
    {
      "orderId": "order_123",
      "restaurantId": "rest_123",
      "status": "DELIVERED",
      "total": 420,
      "placedAt": "2026-12-20T18:00:00Z",
      "items": [...]
    }
  ]
}
\\\

**GET /api/orders/:orderId**
(Requires JWT)
Response:
\\\json
{
  "orderId": "order_123",
  "status": "OUT_FOR_DELIVERY",
  "eta": "2026-12-21T10:30:00Z",
  "items": [...],
  "total": 420
}
\\\

---

## UI/UX Details

### Color & Styling
- **Primary color:** Warm orange (#FF6B35 or similar, typical for food apps)
- **Secondary color:** Soft white/cream background
- **Accent (warnings):** Red (#E74C3C)
- **Success:** Green (#27AE60)
- **Text:** Dark gray/black on light backgrounds

### Font & Typography
- Font family: System fonts or Poppins (clean, modern)
- Chat text: 14–16px
- Headings: 20–24px
- Buttons: 14–16px, bold

### Mobile Responsiveness
- Full-width chat on mobile (< 768px)
- Cart panel collapses into a floating button (bottom-right)
- Touch-friendly button sizes (48px min)
- Swipe to dismiss (optional for modals)

### Accessibility
- Color contrast: AA standard
- Form labels with associated inputs
- Keyboard navigation (Tab, Enter, Escape)
- ARIA labels for cart updates

---

## Interaction Flows

### Flow 1: First-Time User (Sign Up + Onboarding)
1. Land on login page
2. Click "Sign up"
3. Enter email & password → submit
4. Redirected to onboarding (5 questions, one per screen)
5. Complete profile → stored in DB via \/api/auth/profile\
6. Redirected to chat
7. See: "Welcome! Ready to order?"

### Flow 2: Returning User (Log In)
1. Land on login page
2. Enter email & password → submit
3. JWT token stored in localStorage
4. Redirected to chat
5. Chat loads conversation history (optional)

### Flow 3: Ordering via Chat
1. User types: "Something spicy under ₹300 in 30 minutes, no peanuts"
2. Frontend POSTs to \/api/chat/message\
3. Response streams in; tool calls displayed in real-time
4. Cart updates live (paneer tikka added)
5. Agent shows preview: "Here's your order: ₹480 from Meghana's. Confirm?"
6. User clicks confirm or types "yes"
7. Order placed; status updates to PLACED
8. Chat shows tracking info

---

## Error Handling

**Network errors:**
- Retry button after 3 seconds
- Show: "Connection lost. Retrying..."

**Auth errors:**
- 401: Redirect to login
- 403: Session expired; ask to log in again

**Cart errors:**
- Allergen blocked: Show inline error in chat with reason
- Diet conflict: Show inline warning
- Closed restaurant: "This restaurant is closed. Try another."

**Order placement errors:**
- Confirmation expired: "Your confirmation expired. Please preview the order again."
- Invalid items: "Some items are no longer available. Please review your cart."

---

## Minimal Code Guidelines

- Reuse components (buttons, cards, modals)
- Use Tailwind CSS for styling (minimal custom CSS)
- No complex state management; use React hooks (useState, useContext) initially
- API calls via fetch or Axios (keep it simple)
- LocalStorage for JWT token and conversation state only
- No heavy animations; focus on clarity and speed

---

## Testing Checklist (Before Handoff)

- [ ] Sign up with new email works
- [ ] Log in with correct credentials works
- [ ] Onboarding questions save to profile
- [ ] Chat message sends and receives response
- [ ] Cart updates when agent adds item
- [ ] Tool calls display correctly
- [ ] Order preview shows confirmation button
- [ ] Order placement works (confirmation accepted)
- [ ] Mobile layout is responsive
- [ ] Errors display clearly
- [ ] JWT token persists across page reload

---

## Deliverables

1. **Frontend app** (React/Next.js)
2. **Connected to backend** at \/api/*\ endpoints (shown above)
3. **Fully responsive** (desktop & mobile)
4. **Question-by-question onboarding** (not forms)
5. **Live chat with tool call visualization**
6. **Live cart panel with warnings**
7. **Order tracking UI**
8. **README with setup instructions**

---

**Use this prompt directly in Lovable or Bolt.** Provide the API endpoint base URL and they'll handle the rest. Keep the UI minimal and functional—no gold-plating. Focus on user experience, speed, and correctness.

Generated for Twiggy Genie Frontend | 2026-12-21
