from django.db import models
from django.contrib.auth.models import User

class Recipe(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='recipes')
    recipe_name = models.CharField(max_length=255)
    ingredients = models.TextField() # User-provided raw text of available ingredients
    cuisine = models.CharField(max_length=100)
    diet_goal = models.CharField(max_length=100)
    meal_type = models.CharField(max_length=100)
    recipe_content = models.JSONField() # JSON payload containing preparation instructions, healthy alternatives, etc.
    calories = models.IntegerField(default=0)
    protein = models.IntegerField(default=0) # grams
    carbs = models.IntegerField(default=0) # grams
    fat = models.IntegerField(default=0) # grams
    fiber = models.IntegerField(default=0) # grams
    servings = models.IntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'recipes'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.recipe_name} ({self.cuisine} - {self.diet_goal})"


class SavedRecipe(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='saved_recipes')
    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE, related_name='saves')
    saved_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'saved_recipes'
        ordering = ['-saved_at']
        unique_together = ('user', 'recipe') # Avoid saving the same recipe multiple times for the same user

    def __str__(self):
        return f"{self.user.username} saved {self.recipe.recipe_name}"

