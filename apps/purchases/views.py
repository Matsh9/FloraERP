from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import DecimalField, ExpressionWrapper, F, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.core.models import RegistroAuditoria

from .forms import CompraForm, ItemFormSet
from .models import Compra
from .services import cancelar_compra, receber_compra


def admin_required(view):
    return user_passes_test(
        lambda user: user.is_superuser or user.groups.filter(name="Administrador").exists()
    )(view)


def pode_gerir(user):
    return user.is_superuser or user.groups.filter(name="Administrador").exists()


@login_required
def lista(request):
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    status_validos = {value for value, _ in Compra.STATUS}
    compras = Compra.objects.select_related("fornecedor").annotate(
        total_calc=Sum(ExpressionWrapper(
            F("itens__quantidade") * F("itens__custo_unitario"),
            output_field=DecimalField(max_digits=14, decimal_places=2),
        ))
    )
    if q:
        compras = compras.filter(
            Q(fornecedor__razao_social__icontains=q)
            | Q(fornecedor__nome_fantasia__icontains=q)
            | Q(numero_documento__icontains=q)
        )
    if status not in status_validos:
        status = ""
    if status:
        compras = compras.filter(status=status)
    return render(request, "purchases/lista.html", {
        "compras": compras,
        "q": q,
        "status": status,
        "status_opcoes": Compra.STATUS,
        "pode_gerir": pode_gerir(request.user),
    })


@login_required
def detalhe(request, pk):
    compra = get_object_or_404(
        Compra.objects.select_related("fornecedor", "usuario", "recebido_por"),
        pk=pk,
    )
    itens = compra.itens.select_related("produto", "lote")
    return render(request, "purchases/detalhe.html", {
        "compra": compra,
        "itens": itens,
        "total": compra.total,
        "pode_gerir": pode_gerir(request.user),
    })


@login_required
@admin_required
def criar(request):
    form = CompraForm(request.POST if request.method == "POST" else None)
    formset = ItemFormSet(
        request.POST if request.method == "POST" else None,
        instance=Compra(),
    )
    if request.method == "POST" and form.is_valid() and formset.is_valid():
        try:
            with transaction.atomic():
                compra = form.save(commit=False)
                compra.usuario = request.user
                compra.save()
                formset.instance = compra
                formset.save()
                RegistroAuditoria.objects.create(
                    usuario=request.user,
                    acao="compra_criada",
                    entidade="Compra",
                    entidade_id=compra.pk,
                    detalhes=f"Fornecedor {compra.fornecedor}; {compra.itens.count()} item(ns)",
                )
        except IntegrityError:
            form.add_error(None, "Não foi possível registrar a compra. Verifique os produtos e códigos dos lotes.")
        else:
            messages.success(request, "Compra registrada. O estoque só é atualizado ao confirmar o recebimento.")
            return redirect("compra_detalhe", pk=compra.pk)
    return render(request, "purchases/form.html", {
        "form": form,
        "formset": formset,
        "titulo": "Nova compra",
    })


@login_required
@admin_required
@require_POST
def receber(request, pk):
    compra = get_object_or_404(Compra, pk=pk)
    try:
        receber_compra(compra, request.user)
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
    else:
        messages.success(request, "Compra recebida e estoque atualizado.")
    return redirect("compra_detalhe", pk=pk)


@login_required
@admin_required
@require_POST
def cancelar(request, pk):
    compra = get_object_or_404(Compra, pk=pk)
    try:
        cancelar_compra(compra, request.user)
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
    else:
        messages.success(request, "Compra cancelada.")
    return redirect("compra_detalhe", pk=pk)
