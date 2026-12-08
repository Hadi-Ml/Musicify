from django import forms
from django.contrib import admin
from django.contrib.auth.forms import ReadOnlyPasswordHashField
from django.core.exceptions import ValidationError

from .models import Account, Admin, RefreshToken, RegisteredUser, VerificationToken


class AccountChangeForm(forms.ModelForm):
    password = ReadOnlyPasswordHashField(
        label="Password",
        help_text="Raw passwords are not stored; use the password fields to change it.",
    )
    new_password1 = forms.CharField(
        label="New password",
        required=False,
        widget=forms.PasswordInput,
    )
    new_password2 = forms.CharField(
        label="Confirm new password",
        required=False,
        widget=forms.PasswordInput,
    )

    class Meta:
        model = Account
        fields = "__all__"

    def clean(self):
        cleaned = super().clean()
        password1 = cleaned.get("new_password1")
        password2 = cleaned.get("new_password2")
        if password1 or password2:
            if password1 != password2:
                raise ValidationError("The two password fields must match.")
            if len(password1) < 8:
                raise ValidationError("The password must be at least 8 characters.")
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        password = self.cleaned_data.get("new_password1")
        if password:
            user.set_password(password)
        if commit:
            user.save()
        return user


class AccountCreationForm(forms.ModelForm):
    password1 = forms.CharField(label="Password", widget=forms.PasswordInput)
    password2 = forms.CharField(label="Confirm password", widget=forms.PasswordInput)

    class Meta:
        model = Account
        fields = ("email", "display_name", "role", "status", "email_verified")

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("password1") != cleaned.get("password2"):
            raise ValidationError("The two password fields must match.")
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password1"])
        if commit:
            user.save()
        return user


@admin.register(Account)
class AccountAdmin(admin.ModelAdmin):
    form = AccountChangeForm
    add_form = AccountCreationForm
    ordering = ("email",)
    list_display = (
        "email",
        "display_name",
        "role",
        "status",
        "email_verified",
        "is_staff",
        "created_at",
    )
    list_filter = ("role", "status", "email_verified", "is_staff")
    search_fields = ("email", "display_name")
    readonly_fields = ("id", "created_at", "updated_at", "last_login", "failed_attempts")
    fieldsets = (
        (None, {"fields": ("id", "email", "password")}),
        (
            "Profile",
            {"fields": ("display_name", "role", "status", "email_verified")},
        ),
        (
            "Registered user",
            {"fields": ("upload_quota_mb", "last_login_at")},
        ),
        (
            "Admin",
            {"fields": ("admin_level", "department")},
        ),
        (
            "Permissions",
            {"fields": ("is_staff", "is_superuser", "groups", "user_permissions")},
        ),
        (
            "Security",
            {"fields": ("failed_attempts", "locked_until", "last_login")},
        ),
        ("Timestamps", {"fields": ("created_at", "updated_at")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "email",
                    "display_name",
                    "role",
                    "status",
                    "email_verified",
                    "password1",
                    "password2",
                ),
            },
        ),
    )

    def get_fieldsets(self, request, obj=None):
        if obj is None:
            return self.add_fieldsets
        return super().get_fieldsets(request, obj)

    def get_readonly_fields(self, request, obj=None):
        if obj is None:
            return ()
        return self.readonly_fields


@admin.register(RegisteredUser)
class RegisteredUserAdmin(admin.ModelAdmin):
    list_display = ("email", "display_name", "status", "upload_quota_mb", "created_at")
    list_filter = ("status",)
    search_fields = ("email", "display_name")
    exclude = ("password", "groups", "user_permissions", "is_superuser")
    readonly_fields = ("id", "created_at", "updated_at", "last_login")

    def has_add_permission(self, request):
        return False


@admin.register(Admin)
class AdminAccountAdmin(admin.ModelAdmin):
    list_display = ("email", "display_name", "admin_level", "department", "status")
    list_filter = ("admin_level", "status")
    search_fields = ("email", "display_name", "department")
    exclude = ("password", "groups", "user_permissions", "is_superuser")
    readonly_fields = ("id", "created_at", "updated_at", "last_login")

    def has_add_permission(self, request):
        return False


@admin.register(RefreshToken)
class RefreshTokenAdmin(admin.ModelAdmin):
    list_display = ("id", "account", "issued_at", "expires_at", "revoked")
    list_filter = ("revoked",)
    search_fields = ("account__email",)
    readonly_fields = ("id", "account", "token_hash", "issued_at", "expires_at", "device_info")
    list_select_related = ("account",)

    def has_add_permission(self, request):
        return False


@admin.register(VerificationToken)
class VerificationTokenAdmin(admin.ModelAdmin):
    list_display = ("id", "account", "expires_at", "consumed_at")
    list_filter = ("consumed_at",)
    search_fields = ("account__email",)
    readonly_fields = ("id", "account", "token_hash", "expires_at", "consumed_at")
    list_select_related = ("account",)

    def has_add_permission(self, request):
        return False
