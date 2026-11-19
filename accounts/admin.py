from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User, WholesaleBuyer


admin.site.site_header = 'Good Price Wholesale Suppliers Administration'
admin.site.site_title = 'Good Price Wholesale Suppliers Admin'
admin.site.index_title = 'Dashboard'


class CustomUserAdmin(UserAdmin):
    list_display = ('email', 'username', 'phone_number', 'customer_type', 'referral_code', 'is_staff', 'is_superuser', 'roles')
    list_filter = ('is_staff', 'is_superuser', 'is_active', 'customer_type', 'roles')
    fieldsets = (
        (None, {'fields': ('email', 'username', 'password')}),
        ('Personal info', {'fields': ('first_name', 'last_name', 'phone_number')}),
        ('Customer Type', {'fields': ('customer_type',)}),
        ('Referrals', {'fields': ('referral_code', 'referred_by')}),
        ('Roles', {'fields': ('roles',)}),
        ('Permissions', {'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('Important dates', {'fields': ('last_login', 'date_joined')}),
    )
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('email', 'username', 'password1', 'password2', 'phone_number', 'roles'),
        }),
    )
    search_fields = ('email', 'username', 'phone_number', 'referral_code')
    ordering = ('email',)


admin.site.register(User, CustomUserAdmin)


class WholesaleBuyerAdmin(admin.ModelAdmin):
    list_display = ('email', 'username', 'phone_number', 'date_joined')
    list_filter = ('is_active', 'date_joined')
    search_fields = ('email', 'username', 'phone_number')
    readonly_fields = ('email', 'username', 'phone_number', 'date_joined', 'last_login')

    def get_queryset(self, request):
        return super().get_queryset(request).filter(customer_type=User.CustomerType.WHOLESALE)


admin.site.register(WholesaleBuyer, WholesaleBuyerAdmin)
