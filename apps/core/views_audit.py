from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import render
from django.utils.dateparse import parse_date

from .models import RegistroAuditoria


def _is_admin(user):
    return user.is_superuser or user.groups.filter(name="Administrador").exists()


@login_required
@user_passes_test(_is_admin)
def historico_auditoria(request):
    registros = RegistroAuditoria.objects.select_related("usuario").all()
    termo = request.GET.get("q", "").strip()[:100]
    acao = request.GET.get("acao", "").strip()[:100]
    inicio = request.GET.get("inicio", "").strip()
    fim = request.GET.get("fim", "").strip()
    usuario_id = request.GET.get("usuario", "").strip()

    if termo:
        registros = registros.filter(
            Q(acao__icontains=termo)
            | Q(entidade__icontains=termo)
            | Q(entidade_id__icontains=termo)
            | Q(detalhes__icontains=termo)
            | Q(usuario__username__icontains=termo)
        )
    if acao:
        registros = registros.filter(acao__icontains=acao)
    data_inicio = parse_date(inicio) if inicio else None
    data_fim = parse_date(fim) if fim else None
    if data_inicio:
        registros = registros.filter(criado_em__date__gte=data_inicio)
    else:
        inicio = ""
    if data_fim:
        registros = registros.filter(criado_em__date__lte=data_fim)
    else:
        fim = ""
    if usuario_id.isdigit():
        registros = registros.filter(usuario_id=int(usuario_id))

    pagina = Paginator(registros, 30).get_page(request.GET.get("page"))
    return render(request, "core/auditoria.html", {
        "pagina": pagina,
        "registros": pagina.object_list,
        "q": termo,
        "acao_filtro": acao,
        "inicio": inicio,
        "fim": fim,
        "usuario_filtro": usuario_id,
    })
