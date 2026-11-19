from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html
from .models import Store

@admin.register(Store)
class StoreAdmin(admin.ModelAdmin):
    list_display = [
        'name',
        'slug',
        'owner',
        'store_type',
        'status',
        'commission_rate',
        'reports_link',
        'created_at',
        'updated_at',
    ]
    list_filter = ['store_type', 'status', 'created_at']
    search_fields = ['name', 'slug', 'owner__email', 'owner__username']
    readonly_fields = ['slug', 'logo', 'reports_link', 'created_at', 'updated_at']
    fieldsets = [
        (None, {
            'fields': ['name', 'slug', 'owner', 'store_type', 'status']
        }),
        ('Images', {
            'fields': ['logo_file', 'logo', 'banner_image']
        }),
        ('Description & Contact', {
            'fields': ['description', 'contact_email', 'contact_phone']
        }),
        ('Financial', {
            'fields': ['commission_rate']
        }),
        ('Timestamps', {
            'fields': ['created_at', 'updated_at'],
            'classes': ['collapse']
        }),
    ]

    def reports_link(self, obj):
        url = reverse('stores:reports') + f'?store={obj.slug}'
        return format_html('<a href="{}" target="_blank">View Reports</a>', url)
    reports_link.short_description = 'Reports'
