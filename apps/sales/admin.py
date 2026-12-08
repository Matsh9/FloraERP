from django.contrib import admin

from apps.core.admin_utils import SomenteLeituraAdminMixin, badge, brl

from .models import ItemPedido, Pagamento, Pedido

TOM_STATUS = {"aberto": "info", "concluido": "ok", "cancelado": "risco"}


class ItemPedidoInline(SomenteLeituraAdminMixin, admin.TabularInline):
    model = ItemPedido
    extra = 0
    fields = ("nome_item", "quantidade", "preco_unitario", "total")
    readonly_fields = fields


class PagamentoInline(SomenteLeituraAdminMixin, admin.TabularInline):
    model = Pagamento
    extra = 0
    fields = ("forma", "valor", "referencia", "criado_em", "estornado_em")
    readonly_fields = fields


@admin.register(Pedido)
class PedidoAdmin(SomenteLeituraAdminMixin, admin.ModelAdmin):
    """Pedidos só mudam pelo PDV, para preservar estoque, pagamentos e auditoria."""

    list_display = ("numero_curto", "cliente", "atendente", "valor_total", "forma_pagamento", "situacao", "criado_em")
    list_filter = ("status", "forma_pagamento", "criado_em")
    search_fields = ("numero", "cliente__nome", "atendente__username")
    list_select_related = ("cliente", "atendente")
    date_hierarchy = "criado_em"
    list_per_page = 30
    inlines = [ItemPedidoInline, PagamentoInline]

    @admin.display(description="Pedido")
    def numero_curto(self, obj):
        return str(obj.numero)[:8].upper()

    @admin.display(description="Total", ordering="total")
    def valor_total(self, obj):
        return brl(obj.total)

    @admin.display(description="Status", ordering="status")
    def situacao(self, obj):
        return badge(obj.get_status_display(), TOM_STATUS.get(obj.status, "neutro"))
