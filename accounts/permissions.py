from rest_framework import permissions


class IsBuyer(permissions.BasePermission):
    """
    Permission to only allow buyers to access the view.
    """
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.is_buyer()


class IsStoreOwner(permissions.BasePermission):
    """
    Permission to only allow store owners to access the view.
    """
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.is_store_owner()


class IsPlatformAdmin(permissions.BasePermission):
    """
    Permission to only allow platform admins to access the view.
    """
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.is_platform_admin()


class IsBuyerOrStoreOwner(permissions.BasePermission):
    """
    Permission to allow buyers or store owners to access the view.
    """
    def has_permission(self, request, view):
        return request.user.is_authenticated and (
            request.user.is_buyer() or request.user.is_store_owner()
        )


class IsBuyerOrPlatformAdmin(permissions.BasePermission):
    """
    Permission to allow buyers or platform admins to access the view.
    """
    def has_permission(self, request, view):
        return request.user.is_authenticated and (
            request.user.is_buyer() or request.user.is_platform_admin()
        )


class IsStoreOwnerOrPlatformAdmin(permissions.BasePermission):
    """
    Permission to allow store owners or platform admins to access the view.
    """
    def has_permission(self, request, view):
        return request.user.is_authenticated and (
            request.user.is_store_owner() or request.user.is_platform_admin()
        )


class IsAnyRole(permissions.BasePermission):
    """
    Permission to allow any authenticated user with at least one role.
    """
    def has_permission(self, request, view):
        return request.user.is_authenticated and len(request.user.roles) > 0