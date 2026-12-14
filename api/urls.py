from django.urls import path
from rest_framework.permissions import AllowAny
from .views import CsrfView, LoginView, LogoutView, MeView
from .coupon_views import (
    CashierRedemptionView, CashierVerifyView, CouponAcquisitionView, MyCouponDetailView,
    MyCouponsView, PublicCouponTemplateListView,
)
from .recipe_set_views import RecipeSetCreateView, RecipeSetDetailView
from .ai_recipe_views import AIRecommendationView, AIDraftGenerationView, RecipeDiscoveryView
from .recipe_views import (
    PublicRecipeListView, PublicRecipeDetailView, PublicRecipePreviewView,
    SavedRecipeListView, SavedRecipeDetailView,
)
from .account_views import CustomerProfileView, CustomerRegistrationView
from .dashboard_views import BranchDashboardView
from .store_catalog_views import (
    PublicBranchListView, PublicBranchDetailView, PublicLotListView,
    PublicLotDetailView, StaffLotListView, StaffLotDetailView,
    StaffLotAdjustmentView, StaffProductListView,
)
from .time_sale_views import TimeSaleListView, TimeSaleDetailView
from .management_views import (
    BranchSettingsView, BranchMembershipView, ManagedCampaignListView,
    CampaignListView, CampaignDetailView,
)
from .permissions import HasBranchMembership, IsStoreStaff


class BranchDetailView(PublicBranchDetailView, BranchSettingsView):
    def get_permissions(self):
        if getattr(self.request, 'method', None) == 'GET':
            return [AllowAny()]
        return [IsStoreStaff(), HasBranchMembership()]


class CouponTemplateListView(PublicCouponTemplateListView, CampaignListView):
    def get_permissions(self):
        if getattr(self.request, 'method', None) == 'GET':
            return [AllowAny()]
        return [IsStoreStaff(), HasBranchMembership()]

urlpatterns = [
    path('branches', PublicBranchListView.as_view(), name='api-branches'),
    path('branches/<int:branch_id>', BranchDetailView.as_view(), name='api-branch-detail'),
    path('branches/<int:branch_id>/memberships', BranchMembershipView.as_view(), name='api-branch-memberships'),
    path('branches/<int:branch_id>/lots', PublicLotListView.as_view(), name='api-public-lots'),
    path('branches/<int:branch_id>/lots/<int:lot_id>', PublicLotDetailView.as_view(), name='api-public-lot-detail'),
    path('branches/<int:branch_id>/inventory/lots', StaffLotListView.as_view(), name='api-staff-lots'),
    path('branches/<int:branch_id>/inventory/lots/<int:lot_id>', StaffLotDetailView.as_view(), name='api-staff-lot-detail'),
    path('branches/<int:branch_id>/inventory/lots/<int:lot_id>/adjustments', StaffLotAdjustmentView.as_view(), name='api-staff-lot-adjustments'),
    path('branches/<int:branch_id>/time-sales', TimeSaleListView.as_view(), name='api-time-sales'),
    path('branches/<int:branch_id>/time-sales/<int:window_id>', TimeSaleDetailView.as_view(), name='api-time-sale-detail'),
    path('branches/<int:branch_id>/products', StaffProductListView.as_view(), name='api-staff-products'),
    path('auth/csrf', CsrfView.as_view(), name='api-csrf'),
    path('auth/login', LoginView.as_view(), name='api-login'),
    path('auth/logout', LogoutView.as_view(), name='api-logout'),
    path('auth/me', MeView.as_view(), name='api-me'),
    path('auth/register', CustomerRegistrationView.as_view(), name='api-register'),
    path('me/profile', CustomerProfileView.as_view(), name='api-customer-profile'),
    path('branches/<int:branch_id>/recipes', PublicRecipeListView.as_view(), name='api-public-recipes'),
    path('branches/<int:branch_id>/recipes/ai/recommendations', AIRecommendationView.as_view(), name='api-ai-recommendations'),
    path('branches/<int:branch_id>/recipes/discoveries', RecipeDiscoveryView.as_view(), name='api-recipe-discoveries'),
    path('branches/<int:branch_id>/recipes/ai/drafts', AIDraftGenerationView.as_view(), name='api-ai-drafts'),
    path('recipes/<int:recipe_id>', PublicRecipeDetailView.as_view(), name='api-public-recipe-detail'),
    path('branches/<int:branch_id>/recipes/<int:recipe_id>/preview', PublicRecipePreviewView.as_view(), name='api-recipe-preview'),
    path('me/saved-recipes', SavedRecipeListView.as_view(), name='api-saved-recipes'),
    path('me/saved-recipes/<int:recipe_id>', SavedRecipeDetailView.as_view(), name='api-saved-recipe-detail'),
    path('me/recipe-sets', RecipeSetCreateView.as_view(), name='api-recipe-sets'),
    path('me/recipe-sets/<int:id>', RecipeSetDetailView.as_view(), name='api-recipe-set-detail'),
    path('branches/<int:branch_id>/coupon-templates', CouponTemplateListView.as_view(), name='api-coupon-templates'),
    path('branches/<int:branch_id>/coupon-templates/manage', ManagedCampaignListView.as_view(), name='api-managed-coupon-templates'),
    path('branches/<int:branch_id>/coupon-templates/<int:template_id>', CampaignDetailView.as_view(), name='api-coupon-template-detail'),
    path('me/coupons', MyCouponsView.as_view(), name='api-my-coupons'),
    path('me/coupon-acquisitions', CouponAcquisitionView.as_view(), name='api-coupon-acquisitions'),
    path('me/coupons/<uuid:token>', MyCouponDetailView.as_view(), name='api-my-coupon-detail'),
    path('branches/<int:branch_id>/coupons/verify', CashierVerifyView.as_view(), name='api-cashier-verify'),
    path('branches/<int:branch_id>/coupons/<uuid:token>/redemptions', CashierRedemptionView.as_view(), name='api-cashier-redemption'),
    path('branches/<int:branch_id>/dashboard', BranchDashboardView.as_view(), name='api-branch-dashboard'),
]
