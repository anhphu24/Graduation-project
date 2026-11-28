from django.shortcuts import get_object_or_404
from rest_framework.permissions import BasePermission
from accounts.models import Profile
from stores.models import Branch
from stores.permissions import can_manage_branch, memberships_for_user

class IsCustomer(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user.is_authenticated and request.user.is_active and Profile.objects.filter(user=request.user, role='customer').exists())

class IsStoreStaff(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user.is_authenticated and request.user.is_active and memberships_for_user(request.user).exists())

class HasBranchMembership(BasePermission):
    def has_permission(self, request, view):
        if not request.user.is_authenticated or not request.user.is_active:
            return False
        branch = get_object_or_404(Branch, pk=view.kwargs.get('branch_id'))
        return can_manage_branch(request.user, branch)

class IsAdministrator(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user.is_authenticated and request.user.is_active and request.user.is_staff)
