from django.contrib import admin

from apps.core.admin_utils import badge

from .models import Entrega

TOM_STATUS = {"pendente": "alerta", "em_rota": "info", "entregue": "ok", "cancelada": "risco"}


@admin.register(Entrega)
class EntregaAdmin(admin.ModelAdmin):
    list_display = ("pedido", "cliente", "bairro", "data_entrega", "horario_entrega", "responsavel", "situacao")
    list_filter = ("status", "data_entrega")
    search_fields = ("cliente__nome", "telefone", "endereco", "bairro", "responsavel")
    list_select_related = ("pedido", "cliente")
    date_hierarchy = "data_entrega"
    ordering = ("data_entrega", "horario_entrega")
    list_per_page = 30

    @admin.display(description="Status", ordering="status")
    def situacao(self, obj):
        return badge(obj.get_status_display(), TOM_STATUS.get(obj.status, "neutro"))
