from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.db.models import Count, F, Q, Sum
from django.shortcuts import redirect, render
from django.utils import timezone

from apps.catalog.models import Produto
from apps.sales.models import Pedido
from apps.deliveries.models import Entrega
from apps.inventory.models import Lote
from apps.core.search import buscar_global
from apps.reports.services import get_dashboard_sales_summary, get_product_sales_ranking
from apps.core.permissions import is_gerente, pedidos_visiveis


@login_required
def dashboard(request):
    if not is_gerente(request.user):
        return redirect("inicio")
    hoje = timezone.localdate()
    inicio_mes = hoje.replace(day=1)
    is_admin = is_gerente(request.user)
    status_counts = dict(Pedido.objects.values("status").annotate(total=Count("pk")).values_list("status", "total"))
    pedidos_por_status = [
        {"status": status, "nome": nome, "total": status_counts.get(status, 0)}
        for status, nome in Pedido.STATUS
    ]
    entregas_counts = dict(
        Entrega.objects.filter(status__in=["pendente", "em_rota"])
        .values("status").annotate(total=Count("pk")).values_list("status", "total")
    )
    produtos = Produto.objects.filter(ativo=True).aggregate(
        ativos=Count("pk"),
        abaixo_minimo=Count("pk", filter=Q(estoque__lte=F("estoque_minimo"))),
        sem_estoque=Count("pk", filter=Q(estoque=0)),
    )
    lotes_alerta = Lote.objects.filter(
        quantidade_disponivel__gt=0,
        data_validade__isnull=False,
        data_validade__lte=hoje + timedelta(days=30),
    ).count()
    context = {
        "is_admin": is_admin,
        "pedidos_por_status": pedidos_por_status,
        "entregas_pendentes": entregas_counts.get("pendente", 0),
        "entregas_em_rota": entregas_counts.get("em_rota", 0),
        "produtos_ativos": produtos["ativos"],
        "produtos_abaixo_minimo": produtos["abaixo_minimo"],
        "produtos_sem_estoque": produtos["sem_estoque"],
        "lotes_alerta": lotes_alerta,
        "top_produtos": [],
        "ultimas": [],
    }
    if is_admin:
        vendas = get_dashboard_sales_summary(hoje, inicio_mes)
        top_produtos = list(get_product_sales_ranking(inicio_mes, hoje, limit=5))
        maior_quantidade = top_produtos[0]["quantidade"] if top_produtos else 0
        for produto in top_produtos:
            produto["percentual"] = float(produto["quantidade"] / maior_quantidade * 100) if maior_quantidade else 0
        context.update({
            "vendas_hoje": vendas["total_hoje"],
            "pedidos_hoje": vendas["pedidos_hoje"],
            "vendas_mes": vendas["total_mes"],
            "ticket_medio_mes": vendas["ticket_medio_mes"],
            "top_produtos": top_produtos,
            "ultimas": Pedido.objects.select_related("cliente", "atendente").all()[:8],
        })
    return render(request, "dashboard/index.html", context)


@login_required
def inicio(request):
    if is_gerente(request.user):
        return redirect("dashboard")

    hoje = timezone.localdate()
    pedidos = pedidos_visiveis(request.user)
    vendas_hoje = pedidos.filter(status="concluido", concluido_em__date=hoje)
    entregas_pendentes = Entrega.objects.filter(
        pedido__in=pedidos,
        status__in=["pendente", "em_rota"],
    ).count()
    ultimas_vendas = pedidos.select_related("cliente").order_by("-criado_em")[:5]
    return render(request, "core/inicio.html", {
        "nome": request.user.get_full_name() or request.user.username,
        "data_hoje": hoje,
        "vendas_hoje_count": vendas_hoje.count(),
        "vendas_hoje_total": vendas_hoje.aggregate(total=Sum("total"))["total"] or 0,
        "entregas_pendentes": entregas_pendentes,
        "ultimas_vendas": ultimas_vendas,
    })


@login_required
def pesquisa_global(request):
    q = request.GET.get("q", "").strip()[:100]
    return render(request, "core/pesquisa.html", {"q": q, **buscar_global(q, request.user)})
