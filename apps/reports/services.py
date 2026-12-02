import csv
from datetime import date, datetime
from decimal import Decimal

from django.db.models import Count, F, Sum
from django.utils import timezone

from apps.catalog.models import Produto
from apps.inventory.models import Lote
from apps.purchases.models import ItemCompra
from apps.sales.models import ItemPedido, Pagamento, Pedido


def _parse_date(value, default):
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d").date()
        return parsed if parsed.isoformat() == value else default
    except (TypeError, ValueError):
        return default


def get_report_period(params, today=None):
    today = today or timezone.localdate()
    inicio_padrao = today.replace(day=1)
    fim_padrao = today
    inicio = _parse_date(params.get("inicio"), inicio_padrao)
    fim = _parse_date(params.get("fim"), fim_padrao)
    if inicio > fim:
        return inicio_padrao, fim_padrao
    return inicio, fim


def get_report_data(inicio, fim):
    vendas = Pedido.objects.filter(
        status="concluido",
        concluido_em__date__range=(inicio, fim),
    )
    resumo_vendas = vendas.aggregate(total=Sum("total"), pedidos=Count("pk"))
    total_vendido = resumo_vendas["total"] or Decimal("0")
    quantidade_pedidos = resumo_vendas["pedidos"]
    ticket_medio = total_vendido / quantidade_pedidos if quantidade_pedidos else Decimal("0")

    pagamentos = Pagamento.objects.filter(
        pedido__status="concluido",
        pedido__concluido_em__date__range=(inicio, fim),
        estornado_em__isnull=True,
    ).values("forma").annotate(total=Sum("valor"), pagamentos=Count("pk")).order_by("forma")
    nomes_pagamento = dict(Pagamento.FORMA_CHOICES)
    pagamentos = [
        {**linha, "forma_nome": nomes_pagamento[linha["forma"]]}
        for linha in pagamentos
    ]

    itens_vendidos = ItemPedido.objects.filter(
        pedido__status="concluido",
        pedido__concluido_em__date__range=(inicio, fim),
    ).values("nome_item").annotate(
        quantidade=Sum("quantidade"),
        valor=Sum("total"),
    )
    produtos_quantidade = itens_vendidos.order_by("-quantidade", "nome_item")[:10]
    produtos_valor = itens_vendidos.order_by("-valor", "nome_item")[:10]

    estoque_baixo = Produto.objects.filter(
        ativo=True,
        estoque__lte=F("estoque_minimo"),
    ).values("nome", "sku", "estoque", "estoque_minimo").order_by("nome")
    valor_estoque_custo = Lote.objects.aggregate(
        total=Sum(F("quantidade_disponivel") * F("custo_unitario"))
    )["total"] or Decimal("0")

    compras_fornecedor = ItemCompra.objects.filter(
        compra__status="recebida",
        compra__data_compra__range=(inicio, fim),
    ).values(
        "compra__fornecedor__razao_social",
    ).annotate(
        total=Sum(F("quantidade") * F("custo_unitario")),
        compras=Count("compra_id", distinct=True),
    ).order_by("compra__fornecedor__razao_social")

    return {
        "total_vendido": total_vendido,
        "quantidade_pedidos": quantidade_pedidos,
        "ticket_medio": ticket_medio,
        "pagamentos": pagamentos,
        "produtos_quantidade": produtos_quantidade,
        "produtos_valor": produtos_valor,
        "estoque_baixo": estoque_baixo,
        "valor_estoque_custo": valor_estoque_custo,
        "compras_fornecedor": compras_fornecedor,
    }


def report_csv_rows(data):
    rows = [["Relatório", "Descrição", "Quantidade", "Valor"]]
    rows.extend([
        ["Vendas", "Total vendido", "", data["total_vendido"]],
        ["Vendas", "Número de pedidos", data["quantidade_pedidos"], ""],
        ["Vendas", "Ticket médio", "", data["ticket_medio"]],
    ])
    rows.extend([
        ["Vendas por pagamento", linha["forma_nome"], linha["pagamentos"], linha["total"]]
        for linha in data["pagamentos"]
    ])
    rows.extend([
        ["Produtos por quantidade", linha["nome_item"], linha["quantidade"], linha["valor"]]
        for linha in data["produtos_quantidade"]
    ])
    rows.extend([
        ["Produtos por valor", linha["nome_item"], linha["quantidade"], linha["valor"]]
        for linha in data["produtos_valor"]
    ])
    rows.append(["Estoque", "Valor total a custo", "", data["valor_estoque_custo"]])
    rows.extend([
        ["Estoque no mínimo", linha["nome"], linha["estoque"], ""]
        for linha in data["estoque_baixo"]
    ])
    rows.extend([
        ["Compras recebidas", linha["compra__fornecedor__razao_social"], linha["compras"], linha["total"]]
        for linha in data["compras_fornecedor"]
    ])
    return rows


def write_report_csv(response, data):
    writer = csv.writer(response, delimiter=";")
    writer.writerows(report_csv_rows(data))
