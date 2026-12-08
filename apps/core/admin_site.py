from datetime import timedelta
from functools import wraps

from django.contrib.admin import AdminSite
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.db.models import Count, F
from django.utils import timezone

from apps.core.permissions import is_gerente


NOMES_MODELOS = {
    "FichaBotanica": "Fichas botânicas",
    "MovimentacaoEstoque": "Movimentações de estoque",
    "PerdaEstoque": "Perdas de estoque",
}
NOME_APP_AUTH = "Usuários e acesso"


class FloraAdminSite(AdminSite):
    site_header = "FloraERP · Administração"
    site_title = "Administração FloraERP"
    index_title = "Gestão do sistema"
    enable_nav_sidebar = False

    def has_permission(self, request):
        user = request.user
        return user.is_active and (user.is_staff or is_gerente(user))

    def admin_view(self, view, cacheable=False):
        guarded_view = super().admin_view(view, cacheable)

        @wraps(guarded_view)
        def restrict_manager(request, *args, **kwargs):
            user = request.user
            if is_gerente(user) and not user.is_superuser:
                url_name = getattr(request.resolver_match, "url_name", "") or ""
                allowed = {
                    "index",
                    "login",
                    "logout",
                    "password_change",
                    "password_change_done",
                    "jsi18n",
                }
                if url_name not in allowed and not url_name.startswith(
                    ("auth_user_", "auth_group_")
                ):
                    raise PermissionDenied
            return guarded_view(request, *args, **kwargs)

        return restrict_manager

    def get_app_list(self, request, app_label=None):
        app_list = super().get_app_list(request, app_label)
        for app in app_list:
            if app["app_label"] == "auth":
                app["name"] = NOME_APP_AUTH
            for model in app["models"]:
                model["name"] = NOMES_MODELOS.get(model["object_name"], model["name"])
        if not is_gerente(request.user) or request.user.is_superuser:
            return app_list

        allowed_models = {
            get_user_model()._meta.object_name,
            Group._meta.object_name,
        }
        auth_label = get_user_model()._meta.app_label
        allowed_apps = []
        for app in app_list:
            if app["app_label"] != auth_label:
                continue
            app["models"] = [
                model for model in app["models"]
                if model["object_name"] in allowed_models
            ]
            if app["models"]:
                allowed_apps.append(app)
        return allowed_apps

    def _indicadores_equipe(self):
        user_model = get_user_model()
        usuarios = user_model.objects.filter(is_staff=False, is_superuser=False)
        total = usuarios.count()
        ativos = usuarios.filter(is_active=True).count()
        por_perfil = {
            item["groups__name"]: item["total"]
            for item in usuarios.filter(groups__isnull=False)
            .values("groups__name")
            .annotate(total=Count("id", distinct=True))
        }
        sem_perfil = usuarios.filter(groups__isnull=True).count()
        nunca_acessaram = usuarios.filter(is_active=True, last_login__isnull=True).count()
        return [
            {"rotulo": "Usuários ativos", "valor": ativos, "detalhe": f"{total} cadastrados", "tom": "ok"},
            {"rotulo": "Inativos", "valor": total - ativos, "detalhe": "sem acesso ao sistema", "tom": "neutro"},
            {"rotulo": "Gerentes", "valor": por_perfil.get("Gerente", 0) + por_perfil.get("Administrador", 0), "detalhe": "acesso gerencial", "tom": "info"},
            {"rotulo": "Funcionários", "valor": por_perfil.get("Funcionário", 0), "detalhe": "acesso operacional", "tom": "info"},
            {"rotulo": "Sem perfil", "valor": sem_perfil, "detalhe": "precisam de um perfil", "tom": "alerta" if sem_perfil else "neutro"},
            {"rotulo": "Nunca acessaram", "valor": nunca_acessaram, "detalhe": "contas ativas sem login", "tom": "alerta" if nunca_acessaram else "neutro"},
        ]

    def _indicadores_operacao(self):
        from apps.catalog.models import Produto
        from apps.deliveries.models import Entrega
        from apps.inventory.models import Lote
        from apps.sales.models import Pedido

        hoje = timezone.localdate()
        limite = hoje + timedelta(days=30)
        pedidos_hoje = Pedido.objects.filter(criado_em__date=hoje).exclude(status="cancelado")
        return [
            {"rotulo": "Pedidos hoje", "valor": pedidos_hoje.count(), "detalhe": "exceto cancelados", "tom": "ok"},
            {"rotulo": "Estoque baixo", "valor": Produto.objects.filter(ativo=True, estoque__lte=F("estoque_minimo")).count(), "detalhe": "produtos no mínimo ou abaixo", "tom": "alerta"},
            {"rotulo": "Lotes vencendo", "valor": Lote.objects.filter(quantidade_disponivel__gt=0, data_validade__gte=hoje, data_validade__lte=limite).count(), "detalhe": "próximos 30 dias", "tom": "alerta"},
            {"rotulo": "Lotes vencidos", "valor": Lote.objects.filter(quantidade_disponivel__gt=0, data_validade__lt=hoje).count(), "detalhe": "com saldo em estoque", "tom": "risco"},
            {"rotulo": "Entregas pendentes", "valor": Entrega.objects.filter(status__in=["pendente", "em_rota"]).count(), "detalhe": "pendentes ou em rota", "tom": "info"},
        ]

    def index(self, request, extra_context=None):
        contexto = {"indicadores_equipe": self._indicadores_equipe()}
        if request.user.is_superuser:
            contexto["indicadores_operacao"] = self._indicadores_operacao()
        contexto["eh_gerente_restrito"] = is_gerente(request.user) and not request.user.is_superuser
        contexto.update(extra_context or {})
        return super().index(request, contexto)
