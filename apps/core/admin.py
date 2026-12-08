from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group

from .admin_groups import PerfilGroupAdmin
from .models import RegistroAuditoria
from .admin_users import PerfilUserAdmin


admin.site.unregister(get_user_model())
admin.site.register(get_user_model(), PerfilUserAdmin)
admin.site.unregister(Group)
admin.site.register(Group, PerfilGroupAdmin)


@admin.register(RegistroAuditoria)
class RegistroAuditoriaAdmin(admin.ModelAdmin):
    list_display = ("criado_em", "usuario", "acao", "entidade", "entidade_id", "status_http")
    list_filter = ("acao", "entidade", "metodo", "status_http", "criado_em")
    search_fields = ("usuario__username", "acao", "entidade", "entidade_id", "detalhes", "caminho")
    readonly_fields = (
        "usuario", "acao", "entidade", "entidade_id", "detalhes", "metodo",
        "caminho", "endereco_ip", "user_agent", "status_http", "criado_em",
    )
    ordering = ("-criado_em", "-pk")
    date_hierarchy = "criado_em"
    list_select_related = ("usuario",)
    list_per_page = 50

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_view_permission(self, request, obj=None):
        return request.user.is_active and request.user.is_staff

    def has_delete_permission(self, request, obj=None):
        return False
