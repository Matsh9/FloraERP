from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import Group

from apps.core.permissions import is_gerente


class PerfilUserAdmin(UserAdmin):
    manager_groups = ("Gerente", "Funcionário", "Administrador")
    manager_fieldsets = (
        (None, {"fields": ("username", "password")}),
        ("Informações pessoais", {"fields": ("first_name", "last_name", "email")}),
        ("Perfil e acesso", {"fields": ("is_active", "groups")}),
        ("Datas importantes", {"fields": ("last_login", "date_joined")}),
    )
    manager_add_fieldsets = (
        (None, {
            "classes": ("wide",),
            "fields": (
                "username",
                "password1",
                "password2",
                "first_name",
                "last_name",
                "email",
                "is_active",
                "groups",
            ),
        }),
    )

    def has_module_permission(self, request):
        return is_gerente(request.user) or super().has_module_permission(request)

    def has_view_permission(self, request, obj=None):
        if request.user.is_superuser:
            return super().has_view_permission(request, obj)
        if is_gerente(request.user):
            return obj is None or not (obj.is_staff or obj.is_superuser)
        return super().has_view_permission(request, obj)

    def has_add_permission(self, request):
        return is_gerente(request.user) or super().has_add_permission(request)

    def has_change_permission(self, request, obj=None):
        if request.user.is_superuser:
            return super().has_change_permission(request, obj)
        if is_gerente(request.user):
            return obj is None or not (obj.is_staff or obj.is_superuser)
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if is_gerente(request.user) and not request.user.is_superuser:
            return False
        return super().has_delete_permission(request, obj)

    def get_queryset(self, request):
        users = super().get_queryset(request)
        if is_gerente(request.user) and not request.user.is_superuser:
            users = users.filter(is_staff=False, is_superuser=False)
        return users

    def get_fieldsets(self, request, obj=None):
        if is_gerente(request.user) and not request.user.is_superuser:
            if obj is None:
                return self.get_add_fieldsets(request)
            return self.manager_fieldsets
        return super().get_fieldsets(request, obj)

    def get_add_fieldsets(self, request):
        if is_gerente(request.user) and not request.user.is_superuser:
            return self.manager_add_fieldsets
        return super().get_add_fieldsets(request)

    def get_list_display(self, request):
        if is_gerente(request.user) and not request.user.is_superuser:
            return ("username", "first_name", "last_name", "email", "is_active")
        return super().get_list_display(request)

    def get_list_filter(self, request):
        if is_gerente(request.user) and not request.user.is_superuser:
            return ("is_active", "groups", "date_joined")
        return super().get_list_filter(request)

    def formfield_for_manytomany(self, db_field, request, **kwargs):
        if (
            db_field.name == "groups"
            and is_gerente(request.user)
            and not request.user.is_superuser
        ):
            kwargs["queryset"] = Group.objects.filter(name__in=self.manager_groups)
        field = super().formfield_for_manytomany(db_field, request, **kwargs)
        if (
            db_field.name == "groups"
            and field is not None
            and is_gerente(request.user)
            and not request.user.is_superuser
        ):
            field.label = "Perfis de acesso"
            field.help_text = "Selecione um perfil; Gerente concede acesso gerencial."
        return field

    def save_model(self, request, obj, form, change):
        if is_gerente(request.user) and not request.user.is_superuser:
            obj.is_staff = False
            obj.is_superuser = False
        super().save_model(request, obj, form, change)
