(function () {
    function getCartStore() {
        if (!window.Alpine || typeof window.Alpine.store !== 'function') return null;
        return window.Alpine.store('cart');
    }

    document.addEventListener('submit', async function (event) {
        const form = event.target.closest('[data-product-cart-form]');
        if (!form) return;

        event.preventDefault();
        if (form.dataset.submitting === 'true') return;
        form.dataset.submitting = 'true';

        const submitter = event.submitter || form.querySelector('[data-cart-submit]');
        const button = submitter || form.querySelector('[data-cart-submit]');
        const label = button ? button.querySelector('[data-cart-label]') : null;
        const errorEl = form.querySelector('[data-cart-error]');
        const wasDisabled = button ? button.disabled : false;
        const defaultLabel = label ? label.textContent : '';
        const isOrderNow = submitter && submitter.value === 'order_now';

        if (button) button.disabled = true;
        if (label) label.textContent = isOrderNow ? 'Ordering...' : 'Adding...';
        if (errorEl) {
            errorEl.hidden = true;
            errorEl.textContent = '';
        }

        try {
            const formData = new FormData(form);
            const response = await fetch(form.getAttribute('action'), {
                method: 'POST',
                body: formData,
                credentials: 'same-origin',
                headers: {
                    'X-CSRFToken': formData.get('csrfmiddlewaretoken') || '',
                    'Accept': 'application/json'
                }
            });
            const data = await response.json().catch(() => ({}));

            if (!response.ok) {
                if (errorEl) {
                    errorEl.textContent = data.error || data.detail || 'Failed to add to cart';
                    errorEl.hidden = false;
                }
                return;
            }

            if (isOrderNow) {
                window.location.href = form.dataset.checkoutUrl;
                return;
            }

            const cart = getCartStore();
            if (cart) {
                cart.count = data.cart_count !== undefined ? data.cart_count : (cart.count + 1);
                if (typeof cart.saveCart === 'function') cart.saveCart();
            }

            if (label) {
                label.textContent = 'Added!';
                setTimeout(function () {
                    if (label.textContent === 'Added!') label.textContent = defaultLabel;
                }, 2000);
            }
            document.dispatchEvent(new CustomEvent('cart:added', { detail: { el: form } }));
        } catch (err) {
            if (errorEl) {
                errorEl.textContent = err.message || 'Network error. Please try again.';
                errorEl.hidden = false;
            }
        } finally {
            form.dataset.submitting = 'false';
            if (button) button.disabled = wasDisabled;
            if (label && label.textContent !== 'Added!') label.textContent = defaultLabel;
        }
    });
})();
