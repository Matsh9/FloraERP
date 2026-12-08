from django.utils.html import format_html

TONS = {
    "ok": ("#e2f2e8", "#17533e"),
    "alerta": ("#fcefd1", "#734905"),
    "risco": ("#fde7e7", "#952a2a"),
    "info": ("#e7edf3", "#32506b"),
    "neutro": ("#eef1ee", "#4a5651"),
}


def badge(texto, tom="neutro"):
    fundo, cor = TONS.get(tom, TONS["neutro"])
    return format_html(
        '<span class="flora-badge" style="background:{};color:{}">{}</span>',
        fundo, cor, texto,
    )


def brl(valor):
    if valor is None:
        return "—"
    texto = f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {texto}"


class SomenteLeituraAdminMixin:
    """Para registros transacionais: consulta sem criar, editar ou excluir."""

    def has_add_permission(self, request, *args, **kwargs):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
