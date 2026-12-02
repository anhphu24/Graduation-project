from django.urls import path
from .views import CsrfView, LoginView, LogoutView, MeView
from .coupon_views import (
    CashierRedemptionView, CashierVerifyView, MyCouponDetailView,
    MyCouponsView, PublicCouponTemplateListView,
)
from .recipe_set_views import RecipeSetCreateView, RecipeSetDetailView

urlpatterns = [
    path('auth/csrf', CsrfView.as_view(), name='api-csrf'),
    path('auth/login', LoginView.as_view(), name='api-login'),
    path('auth/logout', LogoutView.as_view(), name='api-logout'),
    path('auth/me', MeView.as_view(), name='api-me'),
    path('me/recipe-sets', RecipeSetCreateView.as_view(), name='api-recipe-sets'),
    path('me/recipe-sets/<int:id>', RecipeSetDetailView.as_view(), name='api-recipe-set-detail'),
    path('branches/<int:branch_id>/coupon-templates', PublicCouponTemplateListView.as_view(), name='api-coupon-templates'),
    path('me/coupons', MyCouponsView.as_view(), name='api-my-coupons'),
    path('me/coupons/<uuid:token>', MyCouponDetailView.as_view(), name='api-my-coupon-detail'),
    path('branches/<int:branch_id>/coupons/verify', CashierVerifyView.as_view(), name='api-cashier-verify'),
    path('branches/<int:branch_id>/coupons/<uuid:token>/redemptions', CashierRedemptionView.as_view(), name='api-cashier-redemption'),
]
