from django.contrib import admin
from .models import Recipe, SavedRecipe

@admin.register(Recipe)
class RecipeAdmin(admin.ModelAdmin):
    list_display = ('recipe_name', 'user', 'cuisine', 'diet_goal', 'meal_type', 'servings', 'created_at')
    list_filter = ('cuisine', 'diet_goal', 'meal_type', 'created_at')
    search_fields = ('recipe_name', 'ingredients', 'user__username', 'user__email')
    ordering = ('-created_at',)


@admin.register(SavedRecipe)
class SavedRecipeAdmin(admin.ModelAdmin):
    list_display = ('user', 'recipe', 'saved_at')
    list_filter = ('saved_at',)
    search_fields = ('user__username', 'user__email', 'recipe__recipe_name')
    ordering = ('-saved_at',)
