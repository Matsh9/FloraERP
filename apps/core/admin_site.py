from functools import wraps

from django.contrib.admin import AdminSite
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied

from apps.core.permissions import is_gerente


class FloraAdminSite(AdminSite):
    site_header = "FloraERP · Administração"
    site_title = "Administração FloraERP"
    index_title = "Gestão do sistema"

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
