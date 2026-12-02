from apps.core.models import RegistroAuditoria


def marcar_atividade(request):
    """Marca a requisição após a conclusão de uma alteração de negócio."""
    request._audit_success = True


def registrar_atividade(usuario, acao, *, entidade="", entidade_id="", detalhes=""):
    """Ponto único para registrar eventos de negócio em serviços e views."""
    if usuario is not None and not getattr(usuario, "is_authenticated", False):
        usuario = None
    return RegistroAuditoria.objects.create(
        usuario=usuario,
        acao=str(acao)[:100],
        entidade=str(entidade)[:100],
        entidade_id=str(entidade_id)[:64],
        detalhes=str(detalhes),
    )
