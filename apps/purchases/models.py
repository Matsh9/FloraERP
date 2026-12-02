from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from apps.catalog.models import Produto
from apps.inventory.models import Lote
from apps.suppliers.models import Fornecedor


class Compra(models.Model):
    STATUS = [("pendente", "Pendente"), ("recebida", "Recebida"), ("cancelada", "Cancelada")]

    fornecedor = models.ForeignKey(Fornecedor, on_delete=models.PROTECT, related_name="compras")
    numero_documento = models.CharField("Nota fiscal / documento", max_length=60, blank=True)
    data_compra = models.DateField("Data da compra", default=timezone.localdate)
    status = models.CharField(max_length=12, choices=STATUS, default="pendente", db_index=True)
    observacao = models.TextField("Observação", blank=True)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="compras_registradas")
    recebido_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="compras_recebidas")
    recebido_em = models.DateTimeField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-criado_em"]

    def __str__(self):
        return f"Compra #{self.pk} — {self.fornecedor}"

    @property
    def total(self):
        return sum((i.subtotal for i in self.itens.all()), Decimal("0"))


class ItemCompra(models.Model):
    compra = models.ForeignKey(Compra, on_delete=models.CASCADE, related_name="itens")
    produto = models.ForeignKey(Produto, on_delete=models.PROTECT, related_name="itens_compra")
    quantidade = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    custo_unitario = models.DecimalField("Custo unitário (R$)", max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0"))])
    codigo_lote = models.CharField("Código do lote", max_length=80)
    data_validade = models.DateField("Data de validade")
    lote = models.ForeignKey(Lote, null=True, blank=True, editable=False, on_delete=models.PROTECT, related_name="itens_compra")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["compra", "produto", "codigo_lote"], name="item_compra_lote_unico"),
            models.CheckConstraint(condition=models.Q(quantidade__gt=0), name="item_compra_qtd_positiva"),
            models.CheckConstraint(condition=models.Q(custo_unitario__gte=0), name="item_compra_custo_nao_negativo"),
        ]

    @property
    def subtotal(self):
        return self.quantidade * self.custo_unitario
