import unicodedata
from decimal import Decimal, InvalidOperation

from django.db.models import Q

from apps.catalog.models import Produto
from apps.customers.models import Cliente
from apps.inventory.models import Lote
from apps.purchases.models import Compra
from apps.sales.models import Pagamento, Pedido
from apps.suppliers.models import Fornecedor
from apps.core.permissions import is_gerente, pedidos_visiveis


def _normalizar(texto):
    return "".join(
        caractere
        for caractere in unicodedata.normalize("NFD", texto.casefold())
        if not unicodedata.combining(caractere)
    )


def _valor_decimal(termo):
    try:
        valor = Decimal(termo.replace(",", "."))
        valor_formatado = valor.quantize(Decimal("0.01"))
    except InvalidOperation:
        return None

    if (
        not valor.is_finite()
        or valor != valor_formatado
        or abs(valor_formatado) > Decimal("9999999999.99")
    ):
        return None
    return valor_formatado


def buscar_global(q, user=None):
    if not q:
        return {
            "produtos": Produto.objects.none(),
            "clientes": Cliente.objects.none(),
            "fornecedores": Fornecedor.objects.none(),
            "pedidos": Pedido.objects.none(),
            "lotes": Lote.objects.none(),
            "pagamentos": Pagamento.objects.none(),
            "compras": Compra.objects.none(),
        }

    produtos = Produto.objects.filter(Q(nome__icontains=q) | Q(sku__icontains=q))
    clientes = Cliente.objects.filter(nome__icontains=q)
    fornecedores = Fornecedor.objects.none()
    if user is None or is_gerente(user):
        fornecedores = Fornecedor.objects.filter(
            Q(razao_social__icontains=q)
            | Q(nome_fantasia__icontains=q)
            | Q(cnpj__icontains=q)
            | Q(telefone__icontains=q)
            | Q(email__icontains=q)
        )
    pedidos = pedidos_visiveis(user) if user is not None else Pedido.objects.all()
    pedidos = pedidos.select_related("cliente", "atendente").filter(
        Q(numero__icontains=q)
        | Q(cliente__nome__icontains=q)
        | Q(atendente__username__icontains=q)
        | Q(atendente__first_name__icontains=q)
        | Q(atendente__last_name__icontains=q)
    )
    lotes = Lote.objects.filter(Q(codigo__icontains=q) | Q(produto__nome__icontains=q))

    pagamento_filter = (
        Q(referencia__icontains=q)
        | Q(pedido__numero__icontains=q)
        | Q(pedido__cliente__nome__icontains=q)
    )
    termo_normalizado = _normalizar(q)
    for forma, rotulo in Pagamento.FORMA_CHOICES:
        if termo_normalizado in _normalizar(forma) or termo_normalizado in _normalizar(rotulo):
            pagamento_filter |= Q(forma=forma)
    valor = _valor_decimal(q)
    if valor is not None:
        pagamento_filter |= Q(valor=valor)
    pagamentos = Pagamento.objects.select_related("pedido", "pedido__cliente").filter(
        pagamento_filter
    )
    if user is not None and not is_gerente(user):
        pagamentos = pagamentos.filter(pedido__in=pedidos_visiveis(user))

    compras = Compra.objects.select_related("fornecedor").filter(
        Q(numero_documento__icontains=q) | Q(fornecedor__razao_social__icontains=q)
    )

    return {
        "produtos": produtos.distinct()[:10],
        "clientes": clientes[:10],
        "fornecedores": fornecedores[:10],
        "pedidos": pedidos[:10],
        "lotes": lotes.select_related("produto")[:10],
        "pagamentos": pagamentos[:10],
        "compras": compras[:10],
    }
