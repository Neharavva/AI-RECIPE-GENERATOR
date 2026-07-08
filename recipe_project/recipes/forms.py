from django import forms
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError

class RegistrationForm(forms.Form):
    full_name = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={
            'placeholder': 'Enter your full name',
            'class': 'form-control form-control-lg rounded-pill'
        }),
        label="Full Name"
    )
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={
            'placeholder': 'Enter your email address',
            'class': 'form-control form-control-lg rounded-pill'
        }),
        label="Email Address"
    )
    password = forms.CharField(
        required=True,
        widget=forms.PasswordInput(attrs={
            'placeholder': 'Create password',
            'class': 'form-control form-control-lg rounded-pill'
        }),
        label="Password"
    )
    confirm_password = forms.CharField(
        required=True,
        widget=forms.PasswordInput(attrs={
            'placeholder': 'Confirm password',
            'class': 'form-control form-control-lg rounded-pill'
        }),
        label="Confirm Password"
    )

    def clean_email(self):
        email = self.cleaned_data.get('email').lower()
        if User.objects.filter(username=email).exists() or User.objects.filter(email=email).exists():
            raise ValidationError("A user with this email address already exists.")
        return email

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get("password")
        confirm_password = cleaned_data.get("confirm_password")

        if password and confirm_password and password != confirm_password:
            self.add_error('confirm_password', "Passwords do not match.")
        return cleaned_data


class LoginForm(forms.Form):
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={
            'placeholder': 'Enter email address',
            'class': 'form-control form-control-lg rounded-pill'
        }),
        label="Email Address"
    )
    password = forms.CharField(
        required=True,
        widget=forms.PasswordInput(attrs={
            'placeholder': 'Enter password',
            'class': 'form-control form-control-lg rounded-pill'
        }),
        label="Password"
    )


class RecipeGenerateForm(forms.Form):
    CUISINE_CHOICES = [
        ('Any', 'Any'),
        ('Indian', 'Indian'),
        ('Chinese', 'Chinese'),
        ('Italian', 'Italian'),
        ('Mexican', 'Mexican'),
        ('American', 'American'),
        ('Mediterranean', 'Mediterranean'),
    ]

    DIET_CHOICES = [
        ('Weight Loss', 'Weight Loss'),
        ('Muscle Gain', 'Muscle Gain'),
        ('Balanced Diet', 'Balanced Diet'),
        ('High Protein', 'High Protein'),
        ('Low Carb', 'Low Carb'),
        ('Vegetarian', 'Vegetarian'),
        ('Vegan', 'Vegan'),
    ]

    MEAL_CHOICES = [
        ('Breakfast', 'Breakfast'),
        ('Lunch', 'Lunch'),
        ('Dinner', 'Dinner'),
        ('Snack', 'Snack'),
    ]

    ingredients = forms.CharField(
        widget=forms.Textarea(attrs={
            'rows': 4,
            'placeholder': "Enter ingredients here, one per line.\nExample:\nEggs\nTomato\nOnion\nCheese",
            'class': 'form-control shadow-sm rounded'
        }),
        required=True,
        help_text="Provide lists of ingredients available in your pantry."
    )
    cuisine = forms.ChoiceField(
        choices=CUISINE_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select shadow-sm rounded'}),
        initial='Any'
    )
    diet_goal = forms.ChoiceField(
        choices=DIET_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select shadow-sm rounded'}),
        initial='Balanced Diet'
    )
    meal_type = forms.ChoiceField(
        choices=MEAL_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select shadow-sm rounded'}),
        initial='Lunch'
    )
    servings = forms.IntegerField(
        min_value=1,
        initial=2,
        widget=forms.NumberInput(attrs={
            'placeholder': 'Enter number of servings',
            'class': 'form-control shadow-sm rounded',
            'min': '1',
            'step': '1',
        }),
        label="Servings"
    )
