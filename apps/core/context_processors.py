from datetime import timedelta

from django.db.models import F
from django.utils import timezone

from apps.catalog.models import Produto
from apps.inventory.models import Lote
from apps.core.permissions import is_gerente


def perfil(request):
    return {"is_gerente": is_gerente(request.user)}


def alertas_count(request):
    if not request.user.is_authenticated:
        return {}

    hoje = timezone.localdate()
    baixo = Produto.objects.filter(ativo=True, estoque__lte=F("estoque_minimo")).count()
    validade = Lote.objects.filter(
        quantidade_disponivel__gt=0,
        data_validade__isnull=False,
        data_validade__lte=hoje + timedelta(days=30),
    ).count()
    return {"alertas_count": baixo + validade}
