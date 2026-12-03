import logging

from django.core.exceptions import ValidationError
from django.core.validators import validate_ipv46_address
from django.db.utils import OperationalError, ProgrammingError

from apps.core.audit_context import evento_auditoria_na_requisicao
from apps.core.models import RegistroAuditoria


logger = logging.getLogger(__name__)


class AuditoriaRequisicaoMiddleware:
    """Completa a auditoria de operações de negócio marcadas como concluídas."""

    METODOS_MUTAVEIS = {"POST", "PUT", "PATCH", "DELETE"}

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        token = evento_auditoria_na_requisicao.set(False)
        usuario_antes = getattr(request, "user", None)
        usuario_antes_autenticado = bool(usuario_antes and usuario_antes.is_authenticated)
        try:
            response = self.get_response(request)
        finally:
            evento_detalhado_registrado = evento_auditoria_na_requisicao.get()
            evento_auditoria_na_requisicao.reset(token)

        if request.method not in self.METODOS_MUTAVEIS or response.status_code >= 400:
            return response

        # Captura autenticação e encerramento de sessão sem registrar credenciais.
        if request.path.startswith("/accounts/login/") and getattr(request, "user", None) and request.user.is_authenticated:
            usuario = request.user
            request._audit_success = True
        elif request.path.startswith("/accounts/logout/") and usuario_antes_autenticado:
            usuario = usuario_antes
            request._audit_success = True
        else:
            usuario = usuario_antes

        operacao_admin = request.path.startswith("/admin/")
        if not usuario or not usuario.is_authenticated or not (
            getattr(request, "_audit_success", False) or operacao_admin
        ):
            return response

        # Se esta requisição gravou evento detalhado, não cria um genérico duplicado.
        if evento_detalhado_registrado:
            return response

        ip = request.META.get("REMOTE_ADDR") or None
        if ip:
            try:
                validate_ipv46_address(ip)
            except ValidationError:
                ip = None

        try:
            RegistroAuditoria.objects.create(
                usuario=usuario,
                acao=f"{request.method} {request.path}"[:100],
                entidade="Requisição",
                detalhes=f"Operação de negócio concluída com HTTP {response.status_code}.",
                metodo=request.method,
                caminho=request.path[:255],
                endereco_ip=ip,
                user_agent=request.META.get("HTTP_USER_AGENT", "")[:255],
                status_http=response.status_code,
            )
        except (ProgrammingError, OperationalError):
            logger.exception(
                "Falha ao registrar auditoria de requisição. Verifique migrações pendentes."
            )
        return response
