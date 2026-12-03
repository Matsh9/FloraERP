from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q, CharField
from django.db.models.functions import Cast
from django.shortcuts import render,redirect,get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_date
from apps.core.models import RegistroAuditoria
from apps.core.audit import marcar_atividade
from .models import Entrega
from .forms import EntregaForm
def is_admin(user): return user.is_superuser or user.groups.filter(name="Administrador").exists()
def admin_required(view): return user_passes_test(is_admin)(view)
@login_required
def lista(request):
 qs=Entrega.objects.select_related("pedido","cliente").all()
 status=request.GET.get("status","")
 if status in dict(Entrega.STATUS): qs=qs.filter(status=status)
 inicio_raw=request.GET.get("inicio")
 fim_raw=request.GET.get("fim")
 inicio=parse_date(inicio_raw) if inicio_raw else None
 fim=parse_date(fim_raw) if fim_raw else None
 if inicio is not None: qs=qs.filter(data_entrega__gte=inicio)
 if fim is not None: qs=qs.filter(data_entrega__lte=fim)
 termo=request.GET.get("q","").strip()
 if termo:
  termo_numero=termo.replace("-","").lstrip("#")
  qs=qs.annotate(numero_pedido_texto=Cast("pedido__numero",CharField())).filter(
   Q(cliente__nome__icontains=termo)|Q(numero_pedido_texto__icontains=termo_numero)
  )
 return render(request,"deliveries/lista.html",{"entregas":qs,"status":status,"is_admin":is_admin(request.user)})

@login_required
def detalhe(request,pk):
 entrega=get_object_or_404(Entrega.objects.select_related("pedido","cliente"),pk=pk)
 return render(request,"deliveries/detalhe.html",{"entrega":entrega,"is_admin":is_admin(request.user)})

@login_required
@admin_required
def mudar_status(request,pk):
 if request.method!="POST":
  return redirect("entrega_detalhe",pk=pk)
 entrega=get_object_or_404(Entrega,pk=pk)
 anterior=entrega.status
 novo=request.POST.get("status","")
 transicoes={"pendente":{"em_rota","cancelada"},"em_rota":{"entregue","cancelada"}}
 if novo not in transicoes.get(anterior,set()):
  messages.error(request,"Transição de status não permitida.")
  return redirect("entrega_detalhe",pk=pk)
 try:
  with transaction.atomic():
   entrega.status=novo
   entrega.entregue_em=timezone.now() if novo=="entregue" else None
   entrega.save(update_fields=["status","entregue_em"])
   RegistroAuditoria.objects.create(
    usuario=request.user,acao="alteracao_status_entrega",entidade="Entrega",
    entidade_id=str(entrega.pk),
    detalhes=f"Status alterado de {anterior} para {novo}.",
   )
 except ValidationError as exc:
  messages.error(request,"Não foi possível alterar o status: "+ " ".join(exc.messages))
  return redirect("entrega_detalhe",pk=pk)
 messages.success(request,"Status da entrega atualizado.")
 return redirect("entrega_detalhe",pk=pk)

@login_required
@admin_required
def criar(request):
 f=EntregaForm(request.POST or None)
 if f.is_valid():
  e=f.save(commit=False)
  if e.status=="entregue": e.entregue_em=timezone.now()
  e.full_clean(); e.save(); marcar_atividade(request); messages.success(request,"Entrega registrada."); return redirect("entregas_lista")
 return render(request,"shared/form.html",{"form":f,"titulo":"Agendar entrega"})
@login_required
@admin_required
def editar(request,pk):
 e=get_object_or_404(Entrega,pk=pk); f=EntregaForm(request.POST or None,instance=e)
 if f.is_valid():
  obj=f.save(commit=False)
  obj.status=e.status
  obj.entregue_em=e.entregue_em
  obj.full_clean(); obj.save(); marcar_atividade(request); messages.success(request,"Entrega atualizada."); return redirect("entregas_lista")
 return render(request,"shared/form.html",{"form":f,"titulo":"Atualizar entrega"})
