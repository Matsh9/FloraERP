from django.contrib import admin

from .models import Compra, ItemCompra


class ItemCompraInline(admin.TabularInline):
    model = ItemCompra
    extra = 0
    can_delete = False
    readonly_fields = tuple(field.name for field in ItemCompra._meta.fields)

    def has_add_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Compra)
class CompraAdmin(admin.ModelAdmin):
    list_display = ("id", "fornecedor", "numero_documento", "data_compra", "status", "criado_em")
    list_filter = ("status", "data_compra")
    list_select_related = ("fornecedor",)
    date_hierarchy = "data_compra"
    list_per_page = 30
    search_fields = ("fornecedor__razao_social", "fornecedor__nome_fantasia", "numero_documento")
    readonly_fields = tuple(field.name for field in Compra._meta.fields)
    inlines = [ItemCompraInline]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
