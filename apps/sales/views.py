import json
from decimal import Decimal, InvalidOperation
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import render,redirect,get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.http import urlencode
from apps.catalog.models import FichaBotanica,Produto,Kit
from apps.core.models import RegistroAuditoria
from apps.core.audit import marcar_atividade
from apps.core.utils import normalizar_telefone
from apps.customers.models import Cliente
from .forms import PedidoPersonalizadoForm
from .models import Pedido,ItemPedido,HistoricoStatusPedido
from .services import criar_pedido_personalizado,concluir_pedido,cancelar_pedido,registrar_pagamento,registrar_status_inicial
@login_required
def pdv(request):
 if request.method=="POST":
  try:
   raw=request.POST.get("linhas","[]"); linhas=json.loads(raw)
   if not isinstance(linhas,list) or len(linhas)>100: raise ValidationError("Carrinho inválido.")
   cliente_id=request.POST.get("cliente") or None
   cliente=None
   if cliente_id:
    try: cliente=Cliente.objects.filter(pk=cliente_id,ativo=True).first()
    except (ValueError,TypeError): cliente=None
    if cliente is None: raise ValidationError("Cliente inválido.")
   pedido=Pedido.objects.create(atendente=request.user,cliente=cliente)
   registrar_status_inicial(pedido,request.user)
   concluir_pedido(pedido,linhas,request.POST.get("forma_pagamento"),Decimal(request.POST.get("desconto","0")),request.user)
   marcar_atividade(request); messages.success(request,f"Venda {str(pedido.numero)[:8]} concluída."); return redirect("venda_detalhe",pk=pedido.pk)
  except (ValueError,InvalidOperation,ValidationError,Produto.DoesNotExist,Kit.DoesNotExist) as e:
   if "pedido" in locals() and pedido.pk and pedido.status=="aberto": pedido.delete()
   messages.error(request,e.message if hasattr(e,"message") else str(e))
 produtos=Produto.objects.filter(
    ativo=True, estoque__gt=0
 ).filter(
    Q(lotes__quantidade_disponivel__gt=0)
    & (Q(lotes__data_validade__isnull=True) | Q(lotes__data_validade__gte=timezone.localdate()))
 ).select_related("categoria").distinct()
 return render(request,"sales/pdv.html",{"produtos":produtos,"clientes":Cliente.objects.filter(ativo=True),"kits":Kit.objects.filter(ativo=True).prefetch_related("componentes")})
@login_required
def historico(request):
 qs=Pedido.objects.select_related("cliente","atendente").all()
 status=request.GET.get("status","")
 if status: qs=qs.filter(status=status)
 inicio_raw=request.GET.get("inicio")
 fim_raw=request.GET.get("fim")
 inicio=parse_date(inicio_raw) if inicio_raw else None
 fim=parse_date(fim_raw) if fim_raw else None
 if inicio is not None: qs=qs.filter(criado_em__date__gte=inicio)
 if fim is not None: qs=qs.filter(criado_em__date__lte=fim)
 inicio=inicio_raw
 fim=fim_raw
 return render(request,"sales/historico.html",{"pedidos":qs,"status":status,"inicio":inicio,"fim":fim})
@login_required
def detalhe(request, pk):
    pedido = get_object_or_404(Pedido.objects.select_related("cliente", "atendente").prefetch_related(
        "itens", "itens__alocacoes_lote__lote", "itens__alocacoes_lote__lote__produto", "pagamentos",
        "historicos_status__usuario",
    ), pk=pk)
    pode_cancelar = request.user.is_superuser or request.user.groups.filter(name="Administrador").exists()
    if pedido.status != "concluido":
        guia_indisponivel_motivo = "O guia de cuidados está disponível apenas para vendas concluídas."
    elif not pedido.cliente:
        guia_indisponivel_motivo = "Cadastre um cliente para preparar o guia de cuidados."
    elif not pedido.cliente.whatsapp_normalizado:
        guia_indisponivel_motivo = "O cliente não possui um telefone válido para WhatsApp."
    else:
        guia_indisponivel_motivo = ""
    return render(request, "sales/detalhe.html", {
        "pedido": pedido,
        "historico_status": pedido.historicos_status.all(),
        "pode_cancelar": pode_cancelar,
        "guia_indisponivel_motivo": guia_indisponivel_motivo,
    })


@login_required
@require_POST
def guia_whatsapp(request, pk):
    pedido = get_object_or_404(Pedido.objects.select_related("cliente").prefetch_related(
        "itens__produto", "itens__kit__componentes__produto"
    ), pk=pk)
    if pedido.status != "concluido":
        messages.error(request, "O guia de cuidados está disponível apenas para vendas concluídas.")
        return redirect("venda_detalhe", pk=pk)
    if not pedido.cliente:
        messages.error(request, "Cadastre um cliente para preparar o guia de cuidados.")
        return redirect("venda_detalhe", pk=pk)

    telefone = normalizar_telefone(pedido.cliente.whatsapp or pedido.cliente.telefone)
    if not telefone:
        messages.error(request, "O cliente não possui um telefone válido para WhatsApp.")
        return redirect("venda_detalhe", pk=pk)

    produtos = []
    for item in pedido.itens.all():
        if item.produto_id:
            produtos.append(item.produto)
        if item.kit_id:
            produtos.extend(componente.produto for componente in item.kit.componentes.all())

    linhas_guia = []
    produtos_incluidos = set()
    for produto in produtos:
        if produto.pk in produtos_incluidos:
            continue
        produtos_incluidos.add(produto.pk)
        try:
            ficha = produto.ficha_botanica
        except FichaBotanica.DoesNotExist:
            continue
        linhas_guia.append(
            f"{produto.nome} — iluminação: {ficha.iluminacao}; "
            f"rega: {ficha.rega}; temperatura: {ficha.temperatura}; "
            f"cuidados: {ficha.cuidados_especiais}"
        )

    mensagem = (
        f"Olá, {pedido.cliente.nome}! Obrigado pela compra na FloraERP."
        "\n\nGuia de cuidados:\n" + "\n".join(linhas_guia)
    )
    with transaction.atomic():
        pedido.guia_whatsapp_em = timezone.now()
        pedido.save(update_fields=["guia_whatsapp_em"])
        RegistroAuditoria.objects.create(
            usuario=request.user,
            acao="Guia de cuidados aberto via WhatsApp",
            entidade="Pedido",
            entidade_id=str(pedido.pk),
            detalhes="Guia de cuidados preparado para abertura no WhatsApp.",
        )

    return HttpResponseRedirect(f"https://wa.me/{telefone}?{urlencode({'text': mensagem})}")
@login_required
def comprovante(request,pk): return render(request,"sales/comprovante.html",{"pedido":get_object_or_404(Pedido.objects.prefetch_related("itens","pagamentos"),pk=pk)})
@login_required
def pagamento(request,pk):
 p=get_object_or_404(Pedido.objects.prefetch_related("pagamentos"),pk=pk)
 if request.method=="POST":
  try:
   valor=request.POST.get("valor")
   registrar_pagamento(p, request.POST.get("forma_pagamento"), valor, request.POST.get("referencia",""), request.user)
   marcar_atividade(request); messages.success(request,"Pagamento registrado com sucesso.")
  except ValidationError as e:
   messages.error(request,str(e))
 return redirect("venda_detalhe",pk=pk)

@login_required
@require_POST
def cancelar(request,pk):
 p=get_object_or_404(Pedido,pk=pk)
 if not (request.user.is_superuser or request.user.groups.filter(name="Administrador").exists()):
  messages.error(request,"Somente administradores podem cancelar pedidos."); return redirect("venda_detalhe",pk=pk)
 try:
  cancelar_pedido(p,request.user,request.POST.get("motivo",""))
  messages.success(request,"Pedido cancelado.")
 except ValidationError as e:
  messages.error(request,str(e))
 return redirect("venda_detalhe",pk=pk)
@login_required
def pedido_personalizado(request):
    form = PedidoPersonalizadoForm(request.POST or None)

    if request.method == "POST":
        try:
            raw = request.POST.get("linhas", "[]")
            linhas = json.loads(raw)
            if not isinstance(linhas, list) or not linhas:
                raise ValidationError("Adicione pelo menos um produto ao pedido.")
            if len(linhas) > 100:
                raise ValidationError("O pedido excede o limite de 100 itens.")
            if not form.is_valid():
                raise ValidationError("Informe os dados obrigatórios do pedido.")

            pedido = form.save(commit=False)
            pedido.atendente = request.user
            pedido.save()
            registrar_status_inicial(pedido,request.user)
            criar_pedido_personalizado(pedido, linhas, request.user)
            marcar_atividade(request)
            messages.success(request, f"Pedido personalizado #{str(pedido.numero)[:8]} cadastrado.")
            return redirect("venda_detalhe", pk=pedido.pk)
        except (ValueError, InvalidOperation, ValidationError, Produto.DoesNotExist, Kit.DoesNotExist) as e:
            if "pedido" in locals() and pedido.pk and not pedido.itens.exists():
                pedido.delete()
            mensagem = e.message if hasattr(e, "message") else str(e)
            messages.error(request, mensagem)

    produtos = Produto.objects.filter(ativo=True).select_related("categoria").order_by("nome")
    kits = Kit.objects.filter(ativo=True).prefetch_related("componentes").order_by("nome")
    clientes = Cliente.objects.filter(ativo=True).order_by("nome")
    return render(request, "sales/pedido_personalizado.html", {
        "form": form,
        "produtos": produtos,
        "kits": kits,
        "clientes": clientes,
    })
