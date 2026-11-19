# M-Pesa Integration Points

This document notes where UI updates will be needed once Stage 8's real M-Pesa integration is implemented.

## Payment Method Selection (Stage 11)

### File: `/templates/orders/checkout_payment.html`

The payment method selection is implemented as a self-contained partial system:

**Current Implementation:**
- **Mock Payment**: Test payment method for development (simulates successful payment)
- **Cash on Delivery**: Real COD option with confirmation
- **M-Pesa Placeholder**: Currently shows "M-Pesa (Coming Soon)" - ready for STK Push integration

**Required Update:**
Replace the M-Pesa placeholder partial with the actual STK Push implementation:

```html
<!-- Current placeholder -->
<div id="mpesa-payment" class="hidden">
    <p class="text-sm text-gray-500">M-Pesa integration coming soon</p>
</div>

<!-- Replace with STK Push partial -->
<div id="mpesa-payment" x-show="selectedPayment === 'mpesa'">
    <div x-data="{ ...$fetchWithTimeout(8000), phoneNumber: '', ... }">
        <div class="mb-4">
            <label class="block text-sm font-medium text-gray-700 mb-1">M-Pesa Phone Number</label>
            <input type="tel" x-model="phoneNumber" placeholder="2547XXXXXXXX" 
                   class="w-full px-3 py-2 border border-gray-300 rounded-md">
        </div>
        <button @click="initiateSTKPush()" class="bg-green-600 text-white py-2 px-4 rounded-lg">
            Pay with M-Pesa
        </button>
    </div>
</div>
```

**API Endpoint:**
- Will use `/api/orders/<order_number>/pay-mpesa/` (to be implemented in Stage 8)
- Expected flow: STK Push → User enters PIN on phone → Payment confirmation

## Integration Notes

1. **Self-Contained Design**: The payment step is designed as a self-contained partial, making it easy to swap the M-Pesa implementation without restructuring the entire checkout flow.

2. **API Compatibility**: The existing API endpoint structure from Stage 11 (`/api/orders/<order_number>/pay-mock/`) can be mirrored for M-Pesa (`/api/orders/<order_number>/pay-mpesa/`).

3. **UI Consistency**: The Alpine.js loading states, error handling, and success notifications are already in place and will work with the real M-Pesa implementation.

4. **Fallback Handling**: The plain HTML form fallback will need to include M-Pesa phone number input as a standard form field for when JavaScript is disabled.

## Testing Checklist

Once M-Pesa is integrated:
- [ ] STK Push initiates correctly
- [ ] Phone number validation works
- [ ] Loading states display during STK Push
- [ ] Error handling for failed STK Push
- [ ] Success notification on payment completion
- [ ] Plain HTML fallback works without JavaScript
- [ ] Order confirmation page shows M-Pesa as payment method
