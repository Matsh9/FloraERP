from django.contrib import admin
from apps.core.admin_utils import badge

from .models import PerdaEstoque, MovimentacaoEstoque, Lote

TOM_SITUACAO = {
    "com_saldo": ("Com saldo", "ok"),
    "proximo_vencimento": ("Vence em até 30 dias", "alerta"),
    "vencido": ("Vencido", "risco"),
    "sem_saldo": ("Sem saldo", "neutro"),
}


@admin.register(Lote)
class LoteAdmin(admin.ModelAdmin):
    list_display = ("produto", "codigo", "quantidade_inicial", "quantidade_disponivel", "data_entrada", "data_validade", "situacao_lote")
    list_filter = ("data_validade", "legado")
    list_select_related = ("produto",)
    list_per_page = 30
    date_hierarchy = "data_entrada"
    search_fields = ("produto__nome", "produto__sku", "codigo")
    readonly_fields = tuple(field.name for field in Lote._meta.fields)

    @admin.display(description="Situação")
    def situacao_lote(self, obj):
        texto, tom = TOM_SITUACAO[obj.situacao]
        return badge(texto, tom)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(MovimentacaoEstoque)
class MovimentacaoEstoqueAdmin(admin.ModelAdmin):
    list_display = ("criado_em", "produto", "lote", "tipo", "quantidade", "usuario")
    list_filter = ("tipo", "criado_em")
    list_select_related = ("produto", "lote", "usuario")
    date_hierarchy = "criado_em"
    list_per_page = 30
    search_fields = ("produto__nome", "produto__sku", "lote__codigo", "referencia")
    readonly_fields = tuple(field.name for field in MovimentacaoEstoque._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PerdaEstoque)
class PerdaEstoqueAdmin(admin.ModelAdmin):
    list_display = ("produto", "quantidade", "motivo", "criado_em", "usuario")
    list_filter = ("motivo", "criado_em")
    search_fields = ("produto__nome", "produto__sku")
    list_select_related = ("produto", "usuario")
    date_hierarchy = "criado_em"
    list_per_page = 30
    readonly_fields = tuple(field.name for field in PerdaEstoque._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
