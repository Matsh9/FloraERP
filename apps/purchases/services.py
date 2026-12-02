from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.core.models import RegistroAuditoria
from apps.inventory.services import registrar_entrada

from .models import Compra


@transaction.atomic
def receber_compra(compra, usuario):
    """Recebe a compra: cria um lote por item via registrar_entrada. Tudo ou nada."""
    compra = Compra.objects.select_for_update().select_related("fornecedor").get(pk=compra.pk)
    if compra.status != "pendente":
        raise ValidationError("Somente compras pendentes podem ser recebidas.")
    itens = list(compra.itens.select_related("produto"))
    if not itens:
        raise ValidationError("A compra não possui itens.")
    hoje = timezone.localdate()
    for item in itens:
        item.lote = registrar_entrada(
            item.produto, item.codigo_lote, item.quantidade, hoje, item.data_validade,
            item.custo_unitario, usuario, f"Compra #{compra.pk} — {compra.fornecedor}",
        )
        item.save(update_fields=["lote"])
    compra.status = "recebida"
    compra.recebido_por = usuario
    compra.recebido_em = timezone.now()
    compra.save(update_fields=["status", "recebido_por", "recebido_em"])
    RegistroAuditoria.objects.create(
        usuario=usuario, acao="compra_recebida", entidade="Compra", entidade_id=compra.pk,
        detalhes=f"Fornecedor {compra.fornecedor}; {len(itens)} item(ns); total {compra.total}",
    )
    return compra


@transaction.atomic
def cancelar_compra(compra, usuario):
    compra = Compra.objects.select_for_update().get(pk=compra.pk)
    if compra.status != "pendente":
        raise ValidationError("Somente compras pendentes podem ser canceladas.")
    compra.status = "cancelada"
    compra.save(update_fields=["status"])
    RegistroAuditoria.objects.create(usuario=usuario, acao="compra_cancelada", entidade="Compra", entidade_id=compra.pk)
    return compra
