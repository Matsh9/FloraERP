from functools import wraps

from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.shortcuts import resolve_url

from apps.sales.models import Pedido


def is_gerente(user):
    return user.is_authenticated and (
        user.is_superuser
        or user.groups.filter(name__in=["Gerente", "Administrador"]).exists()
    )


def gerente_required(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(
                request.get_full_path(),
                resolve_url(settings.LOGIN_URL),
            )
        if not is_gerente(request.user):
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return wrapped


def pedidos_visiveis(user):
    pedidos = Pedido.objects.all()
    if not is_gerente(user):
        pedidos = pedidos.filter(atendente=user)
    return pedidos
