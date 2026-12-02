from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.db.models import Count, F, Q
from django.shortcuts import render
from django.utils import timezone

from apps.catalog.models import Produto
from apps.sales.models import Pedido
from apps.deliveries.models import Entrega
from apps.inventory.models import Lote
from apps.suppliers.models import Fornecedor
from apps.reports.services import get_dashboard_sales_summary, get_product_sales_ranking


@login_required
def dashboard(request):
    hoje = timezone.localdate()
    inicio_mes = hoje.replace(day=1)
    is_admin = request.user.is_superuser or request.user.groups.filter(name="Administrador").exists()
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
def pesquisa_global(request):
    q = request.GET.get("q", "").strip()[:100]
    produtos = (Produto.objects.filter(Q(nome__icontains=q) | Q(sku__icontains=q)) if q else Produto.objects.none())

    from apps.customers.models import Cliente

    clientes = Cliente.objects.filter(nome__icontains=q) if q else Cliente.objects.none()
    pedidos = Pedido.objects.filter(numero__icontains=q) if q else Pedido.objects.none()
    lotes = (
        Lote.objects.filter(Q(codigo__icontains=q) | Q(produto__nome__icontains=q))
        if q else Lote.objects.none()
    )
    fornecedores = (
        Fornecedor.objects.filter(
            Q(razao_social__icontains=q)
            | Q(nome_fantasia__icontains=q)
            | Q(cnpj__icontains=q)
            | Q(telefone__icontains=q)
            | Q(email__icontains=q)
        )
        if q else Fornecedor.objects.none()
    )

    return render(request, "core/pesquisa.html", {
        "q": q,
        "produtos": produtos.distinct()[:10],
        "clientes": clientes[:10],
        "pedidos": pedidos[:10],
        "lotes": lotes.select_related("produto")[:10],
        "fornecedores": fornecedores[:10],
    })
