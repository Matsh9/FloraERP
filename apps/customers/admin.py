from django.contrib import admin

from apps.core.admin_utils import badge

from .models import Cliente


@admin.register(Cliente)
class ClienteAdmin(admin.ModelAdmin):
    list_display = ("nome", "telefone", "email", "cidade", "situacao", "criado_em")
    list_filter = ("ativo", "estado", "cidade")
    search_fields = ("nome", "cpf", "telefone", "whatsapp", "email")
    date_hierarchy = "criado_em"
    list_per_page = 30
    readonly_fields = ("criado_em", "atualizado_em")
    fieldsets = (
        ("Contato", {"fields": ("nome", "telefone", "whatsapp", "email", "ativo")}),
        ("Documento", {"fields": ("cpf", "data_nascimento")}),
        ("Endereço", {"fields": ("cep", "endereco", "numero", "complemento", "bairro", "cidade", "estado")}),
        ("Relacionamento", {"fields": ("preferencias", "observacoes")}),
        ("Registro", {"fields": ("criado_em", "atualizado_em"), "classes": ("collapse",)}),
    )

    @admin.display(description="Situação", ordering="ativo")
    def situacao(self, obj):
        return badge("Ativo", "ok") if obj.ativo else badge("Inativo")
