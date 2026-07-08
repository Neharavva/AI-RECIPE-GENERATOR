from django.urls import path
from . import views

urlpatterns = [
    # General / Dashboard
    path('', views.dashboard, name='dashboard'),
    path('dashboard/', views.dashboard, name='dashboard_alias'),
    path('profile/', views.profile_view, name='profile'),
    
    # Authentication
    path('login/', views.login_view, name='login'),
    path('register/', views.register_view, name='register'),
    path('logout/', views.logout_view, name='logout'),
    
    # Recipe Generation
    path('generate/', views.generate_recipe, name='generate_recipe'),
    path('recipe/<int:recipe_id>/', views.recipe_detail, name='recipe_detail'),
    path('recipe/<int:recipe_id>/save/', views.save_recipe, name='save_recipe'),
    path('recipe/<int:recipe_id>/delete/', views.delete_recipe, name='delete_recipe'),
    
    # User pages
    path('history/', views.history_view, name='history'),
    path('favorites/', views.favorites_view, name='favorites'),
    path('favorites/<int:saved_id>/delete/', views.delete_favorite, name='delete_favorite'),
    
    # Admin Panel
    path('admin-dashboard/', views.admin_dashboard, name='admin_dashboard'),
    path('admin-dashboard/user/<int:user_id>/delete/', views.admin_delete_user, name='admin_delete_user'),
    path('admin-dashboard/recipe/<int:recipe_id>/delete/', views.admin_delete_recipe, name='admin_delete_recipe'),
]
