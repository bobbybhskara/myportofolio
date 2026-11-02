from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from rest_framework.permissions import BasePermission, SAFE_METHODS


LOGIN_URL = "main:login"


class IsPortfolioOwnerOrReadOnly(BasePermission):
    message = "Only the portfolio owner can change projects."

    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or request.user.is_superuser


class IsPortfolioOwnerOrEditorOrReadOnly(BasePermission):
    message = "Only the portfolio owner or an Experience editor can change experiences."

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        if not request.user.is_authenticated:
            return False
        if request.user.is_superuser:
            return True
        return (
            request.method in ("PUT", "PATCH")
            and request.user.has_perm("main.change_experience")
        )


def superuser_required(view_func):
    """Allow only authenticated superusers to access a view."""

    @login_required(login_url=LOGIN_URL)
    @wraps(view_func)
    def wrapped_view(request, *args, **kwargs):
        if not request.user.is_superuser:
            raise PermissionDenied

        return view_func(request, *args, **kwargs)

    return wrapped_view


def editor_or_superuser_required(permission):
    """Allow superusers or authenticated users with a change permission."""

    def decorator(view_func):
        @login_required(login_url=LOGIN_URL)
        @wraps(view_func)
        def wrapped_view(request, *args, **kwargs):
            if not (
                request.user.is_superuser
                or request.user.has_perm(permission)
            ):
                raise PermissionDenied

            return view_func(request, *args, **kwargs)

        return wrapped_view

    return decorator
