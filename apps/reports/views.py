import io

from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone

from .services import get_report_data, get_report_period, write_report_csv
from apps.core.permissions import gerente_required


@gerente_required
def index(request):
    inicio, fim = get_report_period(request.GET, timezone.localdate())
    data = get_report_data(inicio, fim)
    if request.GET.get("formato") == "csv":
        buffer = io.StringIO(newline="")
        write_report_csv(buffer, data)
        response = HttpResponse(
            "\ufeff" + buffer.getvalue(),
            content_type="text/csv; charset=utf-8",
        )
        response["Content-Disposition"] = 'attachment; filename="floraerp-relatorios.csv"'
        return response
    return render(request, "reports/index.html", {
        **data,
        "inicio": inicio.isoformat(),
        "fim": fim.isoformat(),
    })


@gerente_required
def exportar_vendas(request):
    request.GET = request.GET.copy()
    request.GET["formato"] = "csv"
    return index(request)
