from django.contrib import admin

from apps.core.admin_utils import badge, brl

from .models import Categoria, FichaBotanica, ItemKit, Kit, Produto


@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    list_display = ("nome", "slug", "total_produtos", "situacao")
    list_filter = ("ativa",)
    search_fields = ("nome", "slug")
    prepopulated_fields = {"slug": ("nome",)}
    list_per_page = 30

    @admin.display(description="Produtos")
    def total_produtos(self, obj):
        return obj.produtos.count()

    @admin.display(description="Situação", ordering="ativa")
    def situacao(self, obj):
        return badge("Ativa", "ok") if obj.ativa else badge("Inativa")


class FichaBotanicaInline(admin.StackedInline):
    model = FichaBotanica
    extra = 0
    can_delete = False
    filter_horizontal = ("complementares",)
    fk_name = "produto"
    classes = ("collapse",)


@admin.register(Produto)
class ProdutoAdmin(admin.ModelAdmin):
    readonly_fields = ("estoque", "data_validade", "criado_em", "atualizado_em")
    list_display = ("nome", "sku", "categoria", "preco", "estoque_atual", "estoque_minimo", "situacao")
    list_filter = ("ativo", "categoria", "unidade")
    search_fields = ("nome", "sku")
    list_select_related = ("categoria",)
    list_per_page = 30
    ordering = ("nome",)
    inlines = [FichaBotanicaInline]
    fieldsets = (
        ("Identificação", {"fields": ("nome", "sku", "categoria", "unidade", "ativo")}),
        ("Preço e custo", {"fields": ("preco_venda", "custo_aquisicao")}),
        ("Estoque", {"fields": ("estoque", "estoque_minimo", "data_validade")}),
        ("Detalhes", {"fields": ("descricao", "imagem"), "classes": ("collapse",)}),
        ("Registro", {"fields": ("criado_em", "atualizado_em"), "classes": ("collapse",)}),
    )

    @admin.display(description="Preço", ordering="preco_venda")
    def preco(self, obj):
        return brl(obj.preco_venda)

    @admin.display(description="Estoque", ordering="estoque")
    def estoque_atual(self, obj):
        return badge(obj.estoque, "risco" if obj.estoque_baixo else "ok")

    @admin.display(description="Situação", ordering="ativo")
    def situacao(self, obj):
        return badge("Ativo", "ok") if obj.ativo else badge("Inativo")


class ItemKitInline(admin.TabularInline):
    model = ItemKit
    extra = 1
    autocomplete_fields = ("produto",)


@admin.register(Kit)
class KitAdmin(admin.ModelAdmin):
    list_display = ("nome", "preco", "total_componentes", "situacao", "criado_em")
    list_filter = ("ativo",)
    search_fields = ("nome",)
    inlines = [ItemKitInline]
    list_per_page = 30

    @admin.display(description="Preço", ordering="preco_venda")
    def preco(self, obj):
        return brl(obj.preco_venda)

    @admin.display(description="Componentes")
    def total_componentes(self, obj):
        return obj.componentes.count()

    @admin.display(description="Situação", ordering="ativo")
    def situacao(self, obj):
        return badge("Ativo", "ok") if obj.ativo else badge("Inativo")


@admin.register(FichaBotanica)
class FichaBotanicaAdmin(admin.ModelAdmin):
    list_display = ("produto", "nome_cientifico", "iluminacao", "temperatura")
    search_fields = ("produto__nome", "nome_cientifico")
    list_select_related = ("produto",)
    autocomplete_fields = ("produto",)
    filter_horizontal = ("complementares",)
    list_per_page = 30
