from django import forms
from django.contrib.auth.models import Group
from django.contrib.auth.admin import GroupAdmin
from django.core.exceptions import ValidationError

from apps.core.permissions import is_gerente


class GrupoPerfilForm(forms.ModelForm):
    class Meta:
        model = Group
        fields = ("name",)

    def clean_name(self):
        name = self.cleaned_data["name"]
        if name not in PerfilGroupAdmin.manager_groups:
            raise ValidationError("Escolha um dos grupos de perfil disponíveis.")
        return name


class PerfilGroupAdmin(GroupAdmin):
    manager_groups = ("Gerente", "Funcionário", "Administrador")
    manager_fieldsets = ((None, {"fields": ("name",)}),)

    def has_module_permission(self, request):
        return is_gerente(request.user) or super().has_module_permission(request)

    def has_view_permission(self, request, obj=None):
        if request.user.is_superuser:
            return super().has_view_permission(request, obj)
        if is_gerente(request.user):
            return obj is None or obj.name in self.manager_groups
        return super().has_view_permission(request, obj)

    def has_add_permission(self, request):
        return is_gerente(request.user) or super().has_add_permission(request)

    def has_change_permission(self, request, obj=None):
        if request.user.is_superuser:
            return super().has_change_permission(request, obj)
        if is_gerente(request.user):
            return obj is None or obj.name in self.manager_groups
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if is_gerente(request.user) and not request.user.is_superuser:
            return False
        return super().has_delete_permission(request, obj)

    def get_queryset(self, request):
        groups = super().get_queryset(request)
        if is_gerente(request.user) and not request.user.is_superuser:
            groups = groups.filter(name__in=self.manager_groups)
        return groups

    def get_fieldsets(self, request, obj=None):
        if is_gerente(request.user) and not request.user.is_superuser:
            return self.manager_fieldsets
        return super().get_fieldsets(request, obj)

    def get_form(self, request, obj=None, **kwargs):
        if is_gerente(request.user) and not request.user.is_superuser:
            kwargs["form"] = GrupoPerfilForm
        return super().get_form(request, obj, **kwargs)

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        if (
            db_field.name == "name"
            and field is not None
            and is_gerente(request.user)
            and not request.user.is_superuser
        ):
            field.label = "Nome do perfil"
            field.help_text = "Perfis disponíveis: Gerente, Funcionário ou Administrador legado."
        return field

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if is_gerente(request.user) and not request.user.is_superuser:
            obj.permissions.clear()
