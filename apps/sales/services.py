from decimal import Decimal, InvalidOperation
from django.db import transaction
from django.core.exceptions import ValidationError
from django.utils import timezone
from apps.catalog.models import Produto, Kit
from apps.core.models import RegistroAuditoria
from apps.inventory.models import MovimentacaoEstoque
from apps.inventory.services import baixar_estoque, devolver_ao_lote
from .models import Pedido, ItemPedido, Pagamento, AlocacaoLote


def _decimal_seguro(valor, campo, *, minimo=None, max_digits=None):
    try:
        numero = Decimal(str(valor))
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError(f"{campo} inválido.")
    if not numero.is_finite():
        raise ValidationError(f"{campo} deve ser um número válido.")
    if minimo is not None and numero < minimo:
        raise ValidationError(f"{campo} deve ser maior ou igual a {minimo}.")
    casas = max(-numero.as_tuple().exponent, 0)
    if casas > 2:
        raise ValidationError(f"{campo} deve ter no máximo duas casas decimais.")
    digitos_inteiros = max(numero.adjusted() + 1, 1) if numero else 1
    if max_digits is not None and digitos_inteiros + casas > max_digits:
        raise ValidationError(f"{campo} excede o limite de {max_digits} dígitos.")
    return numero


TRANSICOES_STATUS_PEDIDO = {
    "aberto": {"concluido", "cancelado"},
    "concluido": {"cancelado"},
    "cancelado": set(),
}


@transaction.atomic
def alterar_status_pedido(pedido, novo_status, usuario, observacao=""):
    from .models import HistoricoStatusPedido

    pedido_atual = Pedido.objects.select_for_update().get(pk=pedido.pk)
    if novo_status not in dict(Pedido.STATUS):
        raise ValidationError("Status de pedido inválido.")
    if novo_status not in TRANSICOES_STATUS_PEDIDO.get(pedido_atual.status, set()):
        raise ValidationError(
            f"Transição de {pedido_atual.get_status_display()} para "
            f"{dict(Pedido.STATUS)[novo_status]} não permitida."
        )

    HistoricoStatusPedido.objects.create(
        pedido=pedido_atual,
        status_anterior=pedido_atual.status,
        status_novo=novo_status,
        usuario=usuario if usuario and getattr(usuario, "is_authenticated", True) else None,
        observacao=observacao,
    )
    pedido_atual.status = novo_status
    pedido_atual.save(update_fields=["status"])
    pedido.status = novo_status
    return pedido


@transaction.atomic
def registrar_status_inicial(pedido, usuario=None):
    from .models import HistoricoStatusPedido

    HistoricoStatusPedido.objects.create(
        pedido=pedido,
        status_anterior="",
        status_novo=pedido.status,
        usuario=usuario if usuario and getattr(usuario, "is_authenticated", True) else None,
        observacao="Pedido criado.",
    )


def _normalizar_pagamentos(forma_pagamento, pagamentos=None):
    if pagamentos is None:
        return [{"forma": forma_pagamento}]
    if isinstance(pagamentos, dict):
        return [pagamentos]
    if isinstance(pagamentos, (list, tuple)):
        if any(not isinstance(item, dict) for item in pagamentos):
            raise ValidationError("Cada pagamento deve possuir dados válidos.")
        return list(pagamentos)
    raise ValidationError("Pagamentos informados em formato inválido.")


@transaction.atomic
def concluir_pedido(pedido, linhas, forma_pagamento, desconto, usuario, pagamentos=None):
    pedido = Pedido.objects.select_for_update().get(pk=pedido.pk)
    if pedido.status!="aberto": raise ValidationError("Somente pedidos abertos podem ser concluídos.")
    if not isinstance(linhas, (list, tuple)) or not linhas:
        raise ValidationError("Adicione pelo menos um item à venda.")
    if len(linhas) > 100:
        raise ValidationError("A venda excede o limite de 100 itens.")
    for linha in linhas:
        if not isinstance(linha, dict):
            raise ValidationError("Um dos itens da venda possui formato inválido.")
        if bool(linha.get("kit_id")) == bool(linha.get("produto_id")):
            raise ValidationError("Cada item deve identificar exatamente um produto ou kit.")
        _decimal_seguro(linha.get("quantidade"), "Quantidade", minimo=Decimal("0.01"), max_digits=8)
    # Bloqueia os produtos em ordem determinística para reduzir deadlocks entre vendas simultâneas.
    ids_produtos = set()
    for linha in linhas:
        if linha.get("kit_id"):
            kit_lock = Kit.objects.get(pk=linha["kit_id"], ativo=True)
            ids_produtos.update(kit_lock.componentes.values_list("produto_id", flat=True))
        else:
            ids_produtos.add(int(linha["produto_id"]))
    list(Produto.objects.select_for_update().filter(pk__in=ids_produtos).order_by("pk"))
    desconto = _decimal_seguro(desconto, "Desconto", minimo=Decimal("0"), max_digits=10)
    if desconto<0: raise ValidationError("Desconto inválido.")
    total=Decimal("0")
    for linha in linhas:
        if not isinstance(linha, dict):
            raise ValidationError("Cada item do pedido deve possuir dados válidos.")
        qtd = _decimal_seguro(linha.get("quantidade"), "Quantidade", minimo=Decimal("0.01"), max_digits=8)
        if linha.get("kit_id"):
            kit=Kit.objects.get(pk=linha["kit_id"],ativo=True)
            comps=list(kit.componentes.select_related("produto"))
            if not comps: raise ValidationError(f"O kit {kit.nome} não possui componentes.")
            for comp in comps:
                p=Produto.objects.select_for_update().get(pk=comp.produto_id)
                necessaria=comp.quantidade*qtd
                if p.estoque<necessaria: raise ValidationError(f"Estoque insuficiente para {p.nome}.")
            nome,preco,produto,kit_obj=kit.nome,kit.preco_venda,None,kit
        else:
            p=Produto.objects.select_for_update().get(pk=linha["produto_id"],ativo=True)
            if p.estoque<qtd: raise ValidationError(f"Estoque insuficiente para {p.nome}.")
            nome,preco,produto,kit_obj=p.nome,p.preco_venda,p,None
        item_total=preco*qtd; total+=item_total
        ItemPedido.objects.create(pedido=pedido,produto=produto,kit=kit_obj,nome_item=nome,quantidade=qtd,preco_unitario=preco,total=item_total)
    if desconto>total: raise ValidationError("O desconto não pode superar o subtotal.")
    pedido.subtotal=total; pedido.desconto=desconto; pedido.total=total-desconto
    if forma_pagamento == "misto" and pagamentos is None:
        raise ValidationError("Informe os pagamentos individuais para venda mista.")
    pagamentos = _normalizar_pagamentos(forma_pagamento, pagamentos)
    if not pagamentos and pedido.total != 0:
        raise ValidationError("Informe ao menos uma forma de pagamento.")

    valor_recebido=Decimal("0")
    lista_pagamentos=[]
    formas_pagamento_validas = dict(Pagamento.FORMA_CHOICES)
    for item in pagamentos:
        metodo = item.get("forma") or forma_pagamento
        minimo_pagamento = Decimal("0") if pedido.total == 0 else Decimal("0.01")
        valor = _decimal_seguro(item.get("valor", pedido.total), "Valor do pagamento", minimo=minimo_pagamento, max_digits=12)
        if metodo not in formas_pagamento_validas:
            raise ValidationError("Forma de pagamento inválida.")
        if pedido.total == 0:
            if valor != 0:
                raise ValidationError("Uma venda com total zero não pode receber pagamento.")
            continue
        if valor<=0: raise ValidationError("Valor do pagamento deve ser maior que zero.")
        valor_recebido += valor
        lista_pagamentos.append({"forma": metodo, "valor": valor, "referencia": item.get("referencia","")})

    if abs(valor_recebido - pedido.total) > Decimal("0.01"):
        raise ValidationError("A soma dos pagamentos deve corresponder ao total da venda.")

    if not lista_pagamentos:
        pedido.forma_pagamento = ""
    elif len(lista_pagamentos) > 1:
        pedido.forma_pagamento = "misto"
    elif forma_pagamento == "misto":
        pedido.forma_pagamento = lista_pagamentos[0]["forma"]
    else:
        pedido.forma_pagamento = forma_pagamento
    pedido.concluido_em=timezone.now(); pedido.save()
    alterar_status_pedido(pedido, "concluido", usuario, "Venda concluída.")

    for item in lista_pagamentos:
        Pagamento.objects.create(pedido=pedido, forma=item["forma"], valor=item["valor"], referencia=item["referencia"])

    for item in pedido.itens.select_related("produto","kit"):
        componentes = [(item.produto, item.quantidade, "")] if item.produto_id else [
            (c.produto, c.quantidade * item.quantidade, f"Componente do kit {item.kit.nome}")
            for c in item.kit.componentes.select_related("produto")
        ]
        for produto, qtd, detalhe in componentes:
            alocacoes = baixar_estoque(produto, qtd, tipo="venda", usuario=usuario,
                referencia=str(pedido.numero), observacao=detalhe or f"Venda {pedido.numero}")
            for lote, quantidade_alocada in alocacoes:
                AlocacaoLote.objects.create(item=item, lote=lote, quantidade=quantidade_alocada)
    return pedido


@transaction.atomic
def registrar_pagamento(pedido, forma_pagamento, valor, referencia="", usuario=None):
    if not forma_pagamento:
        raise ValidationError("Selecione uma forma de pagamento.")
    return pedido.registrar_pagamento(forma_pagamento, valor, referencia)


@transaction.atomic
def cancelar_pedido(pedido, usuario, motivo):
    pedido = Pedido.objects.select_for_update().get(pk=pedido.pk)
    motivo = (motivo or "").strip()
    if not motivo:
        raise ValidationError("Informe o motivo do cancelamento.")
    if pedido.status == "cancelado":
        raise ValidationError("Este pedido já está cancelado.")

    if pedido.status == "concluido":
        itens = list(pedido.itens.select_related("produto", "kit").prefetch_related(
            "alocacoes_lote__lote__produto"
        ))
        if any(not item.alocacoes_lote.all() for item in itens):
            raise ValidationError("Esta venda não possui rastreabilidade dos lotes. Não é possível estornar o estoque automaticamente.")
        ids_produtos = {
            alocacao.lote.produto_id
            for item in itens
            for alocacao in item.alocacoes_lote.all()
        }
        list(Produto.objects.select_for_update().filter(pk__in=ids_produtos).order_by("pk"))
        observacao_estoque = f"Estorno do pedido #{str(pedido.numero)[:8]}"
        for item in itens:
            for alocacao in item.alocacoes_lote.all():
                devolver_ao_lote(
                    alocacao.lote.produto,
                    alocacao.lote,
                    alocacao.quantidade,
                    usuario=usuario,
                    referencia=str(pedido.numero),
                    observacao=observacao_estoque,
                )

    from apps.deliveries.models import Entrega
    Entrega.objects.select_for_update().filter(pedido=pedido).exclude(status="entregue").update(status="cancelada")
    agora = timezone.now()
    pedido.cancelado_em = agora
    pedido.cancelado_por = usuario if usuario and getattr(usuario, "is_authenticated", True) else None
    pedido.motivo_cancelamento = motivo
    pedido.observacoes = (pedido.observacoes + chr(10) + "Cancelamento: " + motivo).strip()
    pedido.save(update_fields=["cancelado_em", "cancelado_por", "motivo_cancelamento", "observacoes"])
    pedido.pagamentos.filter(estornado_em__isnull=True).update(estornado_em=agora)
    alterar_status_pedido(pedido, "cancelado", usuario, motivo)
    RegistroAuditoria.objects.create(
        usuario=usuario if usuario and getattr(usuario, "is_authenticated", True) else None,
        acao="Pedido cancelado",
        entidade="Pedido",
        entidade_id=str(pedido.pk),
        detalhes=f"Pedido #{str(pedido.numero)[:8]} cancelado. Motivo: {motivo}",
    )
    return pedido


@transaction.atomic
def criar_pedido_personalizado(pedido, linhas, usuario):
    pedido = Pedido.objects.select_for_update().get(pk=pedido.pk)
    if pedido.status != "aberto":
        raise ValidationError("Somente pedidos abertos podem receber itens.")
    if not isinstance(linhas, (list, tuple)) or not linhas:
        raise ValidationError("Adicione pelo menos um produto ao pedido.")
    if len(linhas) > 100:
        raise ValidationError("O pedido excede o limite de 100 itens.")
    for linha in linhas:
        if not isinstance(linha, dict):
            raise ValidationError("Um dos itens do pedido possui formato inválido.")
        if bool(linha.get("kit_id")) == bool(linha.get("produto_id")):
            raise ValidationError("Cada item deve identificar exatamente um produto ou kit.")
        _decimal_seguro(linha.get("quantidade"), "Quantidade", minimo=Decimal("0.01"), max_digits=8)

    pedido.atendente = usuario
    ids_produtos = set()
    for linha in linhas:
        if linha.get("kit_id"):
            kit = Kit.objects.select_for_update().get(pk=linha["kit_id"], ativo=True)
            ids_produtos.update(kit.componentes.values_list("produto_id", flat=True))
        else:
            ids_produtos.add(int(linha["produto_id"]))
    list(Produto.objects.select_for_update().filter(pk__in=ids_produtos).order_by("pk"))

    subtotal = Decimal("0")
    for linha in linhas:
        if not isinstance(linha, dict):
            raise ValidationError("Cada item do pedido deve possuir dados válidos.")
        quantidade = _decimal_seguro(linha.get("quantidade"), "Quantidade", minimo=Decimal("0.01"), max_digits=8)

        if linha.get("kit_id"):
            kit = Kit.objects.get(pk=linha["kit_id"], ativo=True)
            nome = kit.nome
            preco = kit.preco_venda
            produto = None
        else:
            produto = Produto.objects.get(pk=linha["produto_id"], ativo=True)
            nome = produto.nome
            preco = produto.preco_venda
            kit = None

        item_total = preco * quantidade
        subtotal += item_total
        ItemPedido.objects.create(
            pedido=pedido,
            produto=produto,
            kit=kit,
            nome_item=nome,
            quantidade=quantidade,
            preco_unitario=preco,
            total=item_total,
        )

    pedido.subtotal = subtotal
    pedido.desconto = Decimal("0")
    pedido.total = subtotal
    pedido.save(update_fields=["atendente", "subtotal", "desconto", "total"])
    return pedido
