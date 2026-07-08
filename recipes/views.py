import os
import json
import logging
import re
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import HttpResponseForbidden

import google.generativeai as genai
from google.api_core.exceptions import PermissionDenied, NotFound, ResourceExhausted, InvalidArgument

from .models import Recipe, SavedRecipe
from .forms import RegistrationForm, LoginForm, RecipeGenerateForm

logger = logging.getLogger(__name__)

# Configure Google Gemini API Key
GEMINI_API_KEY = os.getenv('GEMINI_API_KEY')
if GEMINI_API_KEY and GEMINI_API_KEY != 'YOUR_GEMINI_API_KEY_HERE':
    genai.configure(api_key=GEMINI_API_KEY)


def parse_int_safe(val, default=0):
    if val is None:
        return default
    if isinstance(val, (int, float)):
        return int(val)
    if isinstance(val, str):
        match = re.search(r'\d+', val)
        if match:
            return int(match.group())
    return default


def is_admin(user):
    return user.is_authenticated and (user.is_superuser or user.is_staff)


# =====================================================================
# AUTHENTICATION MODULE
# =====================================================================

def register_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
        
    if request.method == 'POST':
        form = RegistrationForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data['email']
            full_name = form.cleaned_data['full_name']
            password = form.cleaned_data['password']
            
            # Split full name into first and last name
            name_parts = full_name.split(' ', 1)
            first_name = name_parts[0]
            last_name = name_parts[1] if len(name_parts) > 1 else ''
            
            try:
                # Use email as username for built-in User model
                user = User.objects.create_user(
                    username=email,
                    email=email,
                    password=password,
                    first_name=first_name,
                    last_name=last_name
                )
                user.save()
                
                # Automatically login
                authenticated_user = authenticate(username=email, password=password)
                if authenticated_user is not None:
                    login(request, authenticated_user)
                    messages.success(request, f"Welcome to AI Recipe Generator, {full_name}!")
                    return redirect('dashboard')
            except Exception as e:
                logger.error(f"Error in user registration: {str(e)}")
                messages.error(request, "An unexpected error occurred during registration. Please try again.")
    else:
        form = RegistrationForm()
        
    return render(request, 'recipes/register.html', {'form': form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
        
    if request.method == 'POST':
        form = LoginForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data['email'].lower()
            password = form.cleaned_data['password']
            
            user = authenticate(request, username=email, password=password)
            if user is not None:
                login(request, user)
                messages.success(request, f"Welcome back, {user.first_name}!")
                return redirect('dashboard')
            else:
                messages.error(request, "Invalid email address or password.")
    else:
        form = LoginForm()
        
    return render(request, 'recipes/login.html', {'form': form})


def logout_view(request):
    logout(request)
    messages.success(request, "You have been logged out successfully.")
    return redirect('login')


# =====================================================================
# DASHBOARD MODULE
# =====================================================================

@login_required
def dashboard(request):
    user = request.user
    full_name = f"{user.first_name} {user.last_name}".strip() or user.username
    
    total_recipes = Recipe.objects.filter(user=user).count()
    saved_recipes = SavedRecipe.objects.filter(user=user).count()
    recent_recipes = Recipe.objects.filter(user=user).order_by('-created_at')[:4]
    
    context = {
        'full_name': full_name,
        'total_recipes': total_recipes,
        'saved_recipes': saved_recipes,
        'recent_recipes': recent_recipes,
    }
    return render(request, 'recipes/dashboard.html', context)


@login_required
def profile_view(request):
    user = request.user
    full_name = f"{user.first_name} {user.last_name}".strip() or user.username
    
    total_recipes = Recipe.objects.filter(user=user).count()
    saved_recipes = SavedRecipe.objects.filter(user=user).count()
    
    # Calculate favorite diet goal & cuisine
    fav_cuisine = Recipe.objects.filter(user=user).values('cuisine').annotate(count=Count('cuisine')).order_by('-count').first()
    fav_diet = Recipe.objects.filter(user=user).values('diet_goal').annotate(count=Count('diet_goal')).order_by('-count').first()
    
    context = {
        'full_name': full_name,
        'user': user,
        'total_recipes': total_recipes,
        'saved_recipes': saved_recipes,
        'fav_cuisine': fav_cuisine['cuisine'] if fav_cuisine else 'N/A',
        'fav_diet_goal': fav_diet['diet_goal'] if fav_diet else 'N/A',
    }
    return render(request, 'recipes/profile.html', context)


# =====================================================================
# RECIPE GENERATION MODULE (GEMINI INTEGRATION)
# =====================================================================

@login_required
def generate_recipe(request):
    # Check if API Key is set
    api_key_check = os.getenv('GEMINI_API_KEY')
    if not api_key_check or api_key_check == 'YOUR_GEMINI_API_KEY_HERE':
        messages.warning(request, "Google Gemini API Key is not configured. Please add it to your .env file to generate recipes.")
        
    if request.method == 'POST':
        form = RecipeGenerateForm(request.POST)
        if form.is_valid():
            ingredients = form.cleaned_data['ingredients']
            cuisine = form.cleaned_data['cuisine']
            diet_goal = form.cleaned_data['diet_goal']
            meal_type = form.cleaned_data['meal_type']
            servings = int(form.cleaned_data['servings'])
            
            # Read exclude name if generated from recipe details page
            exclude_name = request.POST.get('exclude_name', '')
            exclude_clause = ""
            if exclude_name:
                exclude_clause = f"\n- You MUST generate a COMPLETELY different recipe from '{exclude_name}' or any previously generated recipes using these same ingredients.\n- Do NOT repeat the recipe name, ingredients proportions, or steps from '{exclude_name}'.\n- Provide a fresh perspective or alternative way to use these ingredients."

            # Formulate detailed prompt for Gemini
            prompt = f"""
            You are a professional chef and nutritional expert. Create a complete, practical recipe utilizing ONLY the following available ingredients entered by the user:
            {ingredients}

            CRITICAL INGREDIENT RULES:
            1. The main ingredients in the recipe MUST consist ONLY of the available ingredients entered by the user. Do NOT add any other main ingredients.
            2. You may automatically add ONLY the following allowed pantry ingredients if they are required to prepare the recipe:
               - Oil
               - Salt
               - Water
               - Turmeric powder
               - Red chili powder
               - Black pepper
               - Coriander powder
               - Cumin powder
               - Garam masala
               - Mustard seeds
               - Curry leaves
               - Green chili (optional)
               - Ginger-garlic paste (optional)
               - Lemon juice (optional)
            3. Do NOT automatically add any other ingredients.
            4. You must NEVER add any of the following ingredients unless they are explicitly entered by the user in the available ingredients list:
               - Tomato
               - Onion
               - Potato
               - Paneer
               - Cheese
               - Butter
               - Milk
               - Cream
               - Curd
               - Egg
               - Chicken
               - Fish
               - Mutton
               - Mushroom
               - Carrot
               - Capsicum
               - Spinach
               - Cabbage
               - Cauliflower
               - Corn
               - Peas
               - Beans
               - Beetroot
               - Garlic cloves
               - Ginger pieces
               - Any fruit, vegetable, meat, seafood, dairy product, or grains/pulses not entered by the user.
            5. Never invent or introduce new vegetables, fruits, proteins, dairy products, grains, or pulses not entered by the user.

            Details required:
            - Cuisine Category: {cuisine} (Prefer Indian recipes when appropriate)
            - Diet Goal alignment: {diet_goal}
            - Meal Category: {meal_type}
            - Intended Servings: {servings}

            Constraints:{exclude_clause}
            - Do NOT use beef or pork by default under any circumstances.
            - The preparation and cooking steps MUST be simplified.
            - Use very simple English, suitable for beginners.
            - Keep instructions short, concise, and easy to understand.
            - You MUST have a maximum of 5 to 7 steps total.

            You must output JSON matching this structure exactly. Return ONLY valid JSON:
            {{
              "recipe_name": "Name of the Recipe",
              "short_description": "A mouthwatering 1-2 sentence description",
              "prep_time": "Prep time (e.g. 10 mins)",
              "cook_time": "Cooking time (e.g. 15 mins)",
              "total_time": "Total time (e.g. 25 mins)",
              "difficulty": "Easy/Medium/Hard",
              "user_ingredients": [
                "1 cup ingredient name",
                "2 tbsp ingredient name"
              ],
              "pantry_ingredients": [
                "1 tbsp oil",
                "1 pinch salt"
              ],
              "ingredients_list": [
                "1 cup ingredient name",
                "2 tbsp ingredient name",
                "1 tbsp oil",
                "1 pinch salt"
              ],
              "steps": [
                "Step 1: Short description",
                "Step 2: Short description"
              ],
              "nutrition_info": {{
                "calories": 280,
                "protein": 18,
                "carbohydrates": 8,
                "fat": 19,
                "fiber": 4
              }},
              "serving_size": "Description (e.g. 1 plate / 2 slices)",
              "healthy_alternatives": {{
                "healthier_alternative": "A detail alternative (e.g., Substitute low-fat yogurt for cream)",
                "extra_protein": "A suggestion (e.g., Add egg whites or shredded chicken)",
                "low_calorie": "A suggestion (e.g., Swap bread for lettuce wraps)"
              }},
              "cooking_tips": [
                "Cooking tip 1",
                "Cooking tip 2"
              ]
            }}
            """
            
            raw_response_text = ""
            try:
                # Ensure the API key is configured from .env dynamically
                genai.configure(api_key=os.getenv('GEMINI_API_KEY'))
                
                # Query Google Gemini API with the supported gemini-2.5-flash model
                model = genai.GenerativeModel('gemini-2.5-flash')
                response = model.generate_content(
                    prompt,
                    generation_config={"response_mime_type": "application/json"}
                )
                
                if not response:
                    raise Exception("Empty response received from Gemini API.")
                
                raw_response_text = response.text
                if not raw_response_text:
                    raise Exception("Gemini API returned an empty text body.")
                
                # Parse JSON Response
                recipe_data = json.loads(raw_response_text)
                
                # Extract and clean Nutrition Values safely
                nutri = recipe_data.get('nutrition_info', {})
                calories = parse_int_safe(nutri.get('calories'), 0)
                protein = parse_int_safe(nutri.get('protein'), 0)
                carbs = parse_int_safe(nutri.get('carbohydrates') or nutri.get('carbs'), 0)
                fat = parse_int_safe(nutri.get('fat'), 0)
                fiber = parse_int_safe(nutri.get('fiber'), 0)
                recipe_name = recipe_data.get('recipe_name', 'AI Generated Recipe')
                
                # Create and Save Recipe in MySQL
                recipe = Recipe.objects.create(
                    user=request.user,
                    recipe_name=recipe_name,
                    ingredients=ingredients,
                    cuisine=cuisine,
                    diet_goal=diet_goal,
                    meal_type=meal_type,
                    recipe_content=recipe_data,
                    calories=calories,
                    protein=protein,
                    carbs=carbs,
                    fat=fat,
                    fiber=fiber,
                    servings=servings
                )
                
                messages.success(request, f"Recipe '{recipe_name}' generated successfully!")
                return redirect('recipe_detail', recipe_id=recipe.id)
                
            except PermissionDenied as pde:
                logger.error(f"Gemini API Permission Denied (Invalid Key): {str(pde)}")
                messages.error(request, "Access denied by Gemini API. Please check that your GEMINI_API_KEY in the .env file is correct and valid.")
            except NotFound as nfe:
                logger.error(f"Gemini Model Not Found: {str(nfe)}")
                messages.error(request, "The specified Gemini model 'gemini-2.5-flash' was not found or is not supported in your API region.")
            except ResourceExhausted as ree:
                logger.error(f"Gemini API Rate Limit Exceeded: {str(ree)}")
                messages.error(request, "Gemini API rate limit has been exceeded. Please wait a moment and try generating again.")
            except InvalidArgument as iae:
                logger.error(f"Gemini API Invalid Argument: {str(iae)}")
                messages.error(request, "Invalid parameters provided to the Gemini API. Please check your generation settings.")
            except json.JSONDecodeError as jde:
                logger.error(f"JSON Decode Error from Gemini: {str(jde)}\nRaw response: {raw_response_text}")
                messages.error(request, "Failed to parse the recipe layout generated by the AI. Please try again.")
            except Exception as e:
                logger.error(f"Error generating recipe: {str(e)}\nRaw response body: {raw_response_text}")
                messages.error(request, f"An error occurred while generating the recipe: {str(e)}")
    else:
        form = RecipeGenerateForm()
        
    return render(request, 'recipes/generate.html', {'form': form})


def classify_ingredients(recipe_obj):
    content = recipe_obj.recipe_content or {}
    
    # If they are already defined in the JSON, return them
    if 'user_ingredients' in content and 'pantry_ingredients' in content:
        return content.get('user_ingredients', []), content.get('pantry_ingredients', [])
        
    # Otherwise, dynamically classify based on recipe.ingredients (user input)
    ingredients_list = content.get('ingredients_list', [])
    user_input_raw = recipe_obj.ingredients or ""
    
    # Normalize user input ingredients to lowercase words/phrases
    user_inputs = []
    for line in user_input_raw.split('\n'):
        # Split by typical separators like commas in case user inputs multiple in one line
        parts = re.split(r'[,;]', line)
        for part in parts:
            part = part.strip().lower()
            if part:
                # Remove common plural suffix and extra spaces
                part_clean = re.sub(r's$', '', part) # singularize simple words
                user_inputs.append(part)
                if part_clean and part_clean != part:
                    user_inputs.append(part_clean)
            
    # List of pantry keywords/substrings
    pantry_keywords = [
        'oil', 'salt', 'water', 'turmeric', 'chili', 'chilli', 'pepper', 
        'coriander', 'cumin', 'garam masala', 'mustard', 'curry leaf', 
        'curry leaves', 'ginger-garlic', 'lemon'
    ]
    
    user_ings = []
    pantry_ings = []
    
    for ing in ingredients_list:
        ing_lower = ing.lower()
        
        # Check if it matches any user input
        matched_user = False
        for u in user_inputs:
            if u in ing_lower or ing_lower in u:
                matched_user = True
                break
                
        if matched_user:
            user_ings.append(ing)
        else:
            # Check if it matches any pantry keyword
            matched_pantry = False
            for p in pantry_keywords:
                if p in ing_lower:
                    matched_pantry = True
                    break
            if matched_pantry:
                pantry_ings.append(ing)
            else:
                # Fallback to user ingredient if not recognized as pantry
                user_ings.append(ing)
                
    return user_ings, pantry_ings


@login_required
def recipe_detail(request, recipe_id):
    recipe = get_object_or_404(Recipe, id=recipe_id)
    
    # Restrict users to only view their own recipes unless they are admins
    if recipe.user != request.user and not is_admin(request.user):
        return HttpResponseForbidden("You are not authorized to view this recipe.")
        
    saved_recipe = SavedRecipe.objects.filter(user=request.user, recipe=recipe).first()
    is_saved = saved_recipe is not None
    
    # Obtain JSON components from JSONField
    content = recipe.recipe_content
    
    user_ingredients, pantry_ingredients = classify_ingredients(recipe)
    
    context = {
        'recipe': recipe,
        'is_saved': is_saved,
        'saved_recipe': saved_recipe,
        'content': content,
        'ingredients_list': content.get('ingredients_list', []),
        'user_ingredients': user_ingredients,
        'pantry_ingredients': pantry_ingredients,
        'steps': content.get('steps', []),
        'nutrition_info': content.get('nutrition_info', {}),
        'healthy_alternatives': content.get('healthy_alternatives', {}),
        'cooking_tips': content.get('cooking_tips', []),
    }
    return render(request, 'recipes/recipe_detail.html', context)


@login_required
def save_recipe(request, recipe_id):
    recipe = get_object_or_404(Recipe, id=recipe_id)
    
    # Verify owner
    if recipe.user != request.user:
        return HttpResponseForbidden("Action denied.")
        
    saved, created = SavedRecipe.objects.get_or_create(user=request.user, recipe=recipe)
    if created:
        messages.success(request, f"Recipe '{recipe.recipe_name}' added to favorites!")
    else:
        messages.info(request, "Recipe is already saved to favorites.")
        
    return redirect('recipe_detail', recipe_id=recipe.id)


@login_required
def delete_recipe(request, recipe_id):
    recipe = get_object_or_404(Recipe, id=recipe_id)
    
    # Verify owner
    if recipe.user != request.user:
        return HttpResponseForbidden("Action denied.")
        
    recipe.delete()
    messages.success(request, "Recipe removed from history.")
    return redirect('history')


# =====================================================================
# USER HISTORY & FAVORITES
# =====================================================================

@login_required
def history_view(request):
    query = request.GET.get('q', '')
    cuisine = request.GET.get('cuisine', '')
    diet_goal = request.GET.get('diet_goal', '')
    
    recipes_list = Recipe.objects.filter(user=request.user)
    
    if query:
        recipes_list = recipes_list.filter(
            Q(recipe_name__icontains=query) |
            Q(ingredients__icontains=query)
        )
    if cuisine and cuisine != 'Any':
        recipes_list = recipes_list.filter(cuisine=cuisine)
    if diet_goal:
        recipes_list = recipes_list.filter(diet_goal=diet_goal)
        
    paginator = Paginator(recipes_list, 10) # 10 recipes per page
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    # Cuisine and diet options for filter lists
    cuisine_choices = ['Any', 'Indian', 'Chinese', 'Italian', 'Mexican', 'American', 'Mediterranean']
    diet_choices = ['Weight Loss', 'Muscle Gain', 'Balanced Diet', 'High Protein', 'Low Carb', 'Vegetarian', 'Vegan']
    
    context = {
        'page_obj': page_obj,
        'query': query,
        'cuisine': cuisine,
        'diet_goal': diet_goal,
        'cuisine_choices': cuisine_choices,
        'diet_choices': diet_choices,
    }
    return render(request, 'recipes/history.html', context)


@login_required
def favorites_view(request):
    query = request.GET.get('q', '')
    cuisine = request.GET.get('cuisine', '')
    
    saved_list = SavedRecipe.objects.filter(user=request.user).select_related('recipe')
    
    if query:
        saved_list = saved_list.filter(
            Q(recipe__recipe_name__icontains=query) |
            Q(recipe__ingredients__icontains=query)
        )
    if cuisine and cuisine != 'Any':
        saved_list = saved_list.filter(recipe__cuisine=cuisine)
        
    cuisine_choices = ['Any', 'Indian', 'Chinese', 'Italian', 'Mexican', 'American', 'Mediterranean']
    
    context = {
        'saved_list': saved_list,
        'query': query,
        'cuisine': cuisine,
        'cuisine_choices': cuisine_choices,
    }
    return render(request, 'recipes/favorites.html', context)


@login_required
def delete_favorite(request, saved_id):
    saved = get_object_or_404(SavedRecipe, id=saved_id)
    
    # Verify owner
    if saved.user != request.user:
        return HttpResponseForbidden("Action denied.")
        
    recipe_name = saved.recipe.recipe_name
    saved.delete()
    messages.success(request, f"Recipe '{recipe_name}' removed from favorites.")
    return redirect('favorites')


# =====================================================================
# ADMIN PANEL
# =====================================================================

@user_passes_test(is_admin, login_url='login')
def admin_dashboard(request):
    # Query Parameters
    user_query = request.GET.get('user_q', '')
    recipe_query = request.GET.get('recipe_q', '')
    
    # General Platform Statistics
    total_users = User.objects.count()
    total_recipes = Recipe.objects.count()
    total_saved = SavedRecipe.objects.count()
    
    # Group and counts
    pop_cuisine_q = Recipe.objects.values('cuisine').annotate(count=Count('cuisine')).order_by('-count').first()
    pop_cuisine = pop_cuisine_q['cuisine'] if pop_cuisine_q else 'N/A'
    
    pop_diet_q = Recipe.objects.values('diet_goal').annotate(count=Count('diet_goal')).order_by('-count').first()
    pop_diet = pop_diet_q['diet_goal'] if pop_diet_q else 'N/A'
    
    # User listings & Search
    users_list = User.objects.annotate(
        gen_count=Count('recipes', distinct=True),
        saved_count=Count('saved_recipes', distinct=True)
    )
    if user_query:
        users_list = users_list.filter(
            Q(first_name__icontains=user_query) |
            Q(last_name__icontains=user_query) |
            Q(email__icontains=user_query)
        )
        
    # Recipe listings & Search
    recipes_list = Recipe.objects.select_related('user').annotate(
        save_count=Count('saves')
    )
    if recipe_query:
        recipes_list = recipes_list.filter(
            Q(recipe_name__icontains=recipe_query) |
            Q(cuisine__icontains=recipe_query) |
            Q(diet_goal__icontains=recipe_query)
        )
        
    # Paginations for lists
    user_paginator = Paginator(users_list.order_by('-date_joined'), 5)
    user_page = request.GET.get('user_page')
    users_obj = user_paginator.get_page(user_page)
    
    recipe_paginator = Paginator(recipes_list.order_by('-created_at'), 5)
    recipe_page = request.GET.get('recipe_page')
    recipes_obj = recipe_paginator.get_page(recipe_page)
    
    context = {
        'total_users': total_users,
        'total_recipes': total_recipes,
        'total_saved': total_saved,
        'pop_cuisine': pop_cuisine,
        'pop_diet': pop_diet,
        'users': users_obj,
        'recipes': recipes_obj,
        'user_q': user_query,
        'recipe_q': recipe_query,
    }
    return render(request, 'recipes/admin_dashboard.html', context)


@user_passes_test(is_admin, login_url='login')
def admin_delete_user(request, user_id):
    user = get_object_or_404(User, id=user_id)
    if user.is_superuser:
        messages.error(request, "Cannot delete superuser accounts.")
    else:
        user_name = f"{user.first_name} {user.last_name}" or user.username
        user.delete()
        messages.success(request, f"User '{user_name}' deleted successfully.")
    return redirect('admin_dashboard')


@user_passes_test(is_admin, login_url='login')
def admin_delete_recipe(request, recipe_id):
    recipe = get_object_or_404(Recipe, id=recipe_id)
    recipe_name = recipe.recipe_name
    recipe.delete()
    messages.success(request, f"Recipe '{recipe_name}' deleted successfully from database.")
    return redirect('admin_dashboard')
