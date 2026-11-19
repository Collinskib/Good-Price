def customer_defaults(request):
    """
    Add customer-type defaults to every template context. The shop now shows
    wholesale prices to everyone, so wholesale is always the active tier.
    """
    return {
        'default_purchase_type': 'wholesale',
        'user_can_wholesale': True,
        'wholesale_status': 'wholesale',
    }
