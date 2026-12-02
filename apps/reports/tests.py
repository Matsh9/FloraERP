import csv
from datetime import datetime, time, timedelta
from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.catalog.models import Categoria, Produto
from apps.inventory.models import Lote
from apps.purchases.models import Compra, ItemCompra
from apps.sales.models import ItemPedido, Pagamento, Pedido
from apps.suppliers.models import Fornecedor


class ReportViewTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_superuser("report-admin", "admin@example.com", "senha123")
        self.user = User.objects.create_user("report-user", password="senha123")
        self.hoje = timezone.localdate()
        self.primeiro_dia = self.hoje.replace(day=1)
        self.categoria = Categoria.objects.create(nome="Relatórios", slug="relatorios")
        self.produto = Produto.objects.create(
            nome="Rosa",
            sku="REP-ROSA",
            categoria=self.categoria,
            preco_venda=Decimal("10.00"),
            custo_aquisicao=Decimal("4.00"),
            estoque=2,
            estoque_minimo=2,
        )
        Lote.objects.create(
            produto=self.produto,
            codigo="REP-LOTE",
            quantidade_inicial=2,
            quantidade_disponivel=2,
            custo_unitario=Decimal("3.00"),
            data_entrada=self.hoje,
            legado=True,
        )
        self.pedido_atual = self.criar_pedido("concluido", Decimal("100.00"), self.hoje)
        self.pedido_cancelado = self.criar_pedido("cancelado", Decimal("500.00"), self.hoje)
        self.pedido_anterior = self.criar_pedido(
            "concluido",
            Decimal("250.00"),
            self.primeiro_dia - timedelta(days=1),
        )
        Pagamento.objects.create(pedido=self.pedido_atual, forma="pix", valor=Decimal("100.00"))
        ItemPedido.objects.create(
            pedido=self.pedido_atual,
            produto=self.produto,
            nome_item="Rosa",
            quantidade=Decimal("2"),
            preco_unitario=Decimal("50.00"),
            total=Decimal("100.00"),
        )
        ItemPedido.objects.create(
            pedido=self.pedido_cancelado,
            produto=self.produto,
            nome_item="Produto cancelado",
            quantidade=Decimal("5"),
            preco_unitario=Decimal("100.00"),
            total=Decimal("500.00"),
        )

    def criar_pedido(self, status, total, dia):
        concluido_em = timezone.make_aware(datetime.combine(dia, time(12, 0)))
        return Pedido.objects.create(
            status=status,
            total=total,
            concluido_em=concluido_em,
        )

    def test_totals_filter_period_and_exclude_cancelled_orders(self):
        self.client.force_login(self.admin)
        response = self.client.get(
            reverse("relatorios_index"),
            {"inicio": self.primeiro_dia.isoformat(), "fim": self.hoje.isoformat()},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_vendido"], Decimal("100.00"))
        self.assertEqual(response.context["quantidade_pedidos"], 1)
        self.assertEqual(response.context["ticket_medio"], Decimal("100.00"))
        self.assertEqual(list(response.context["produtos_quantidade"])[0]["nome_item"], "Rosa")
        self.assertEqual(response.context["valor_estoque_custo"], Decimal("6"))
        self.assertEqual(list(response.context["estoque_baixo"])[0]["sku"], "REP-ROSA")

    def test_invalid_dates_use_current_month_defaults(self):
        self.client.force_login(self.admin)
        response = self.client.get(
            reverse("relatorios_index"),
            {"inicio": "not-a-date", "fim": "2026-99-99"},
        )
        self.assertEqual(response.context["inicio"], self.primeiro_dia.isoformat())
        self.assertEqual(response.context["fim"], self.hoje.isoformat())
        self.assertEqual(response.context["total_vendido"], Decimal("100.00"))

    def test_purchase_totals_include_only_received_purchases(self):
        fornecedor = Fornecedor.objects.create(razao_social="Fornecedor Relatórios")
        recebida = Compra.objects.create(
            fornecedor=fornecedor,
            status="recebida",
            data_compra=self.hoje,
            usuario=self.admin,
        )
        pendente = Compra.objects.create(
            fornecedor=fornecedor,
            status="pendente",
            data_compra=self.hoje,
            usuario=self.admin,
        )
        for compra, codigo, quantidade, custo in (
            (recebida, "RECEBIDA-1", Decimal("2"), Decimal("15.00")),
            (pendente, "PENDENTE-1", Decimal("4"), Decimal("25.00")),
        ):
            ItemCompra.objects.create(
                compra=compra,
                produto=self.produto,
                quantidade=quantidade,
                custo_unitario=custo,
                codigo_lote=codigo,
                data_validade=self.hoje + timedelta(days=30),
            )

        self.client.force_login(self.admin)
        response = self.client.get(reverse("relatorios_index"))
        linha = list(response.context["compras_fornecedor"])[0]
        self.assertEqual(linha["compra__fornecedor__razao_social"], "Fornecedor Relatórios")
        self.assertEqual(linha["compras"], 1)
        self.assertEqual(linha["total"], Decimal("30.00"))

    def test_csv_has_utf8_bom_header_and_report_rows(self):
        self.client.force_login(self.admin)
        response = self.client.get(
            reverse("relatorios_index"),
            {
                "inicio": self.primeiro_dia.isoformat(),
                "fim": self.hoje.isoformat(),
                "formato": "csv",
            },
        )
        self.assertTrue(response.content.startswith(b"\xef\xbb\xbf"))
        rows = list(csv.reader(StringIO(response.content.decode("utf-8-sig")), delimiter=";"))
        self.assertEqual(rows[0], ["Relatório", "Descrição", "Quantidade", "Valor"])
        self.assertIn(["Vendas", "Total vendido", "", "100"], rows)
        self.assertIn(["Estoque", "Valor total a custo", "", "6"], rows)

    def test_admin_can_access_and_common_or_anonymous_cannot(self):
        url = reverse("relatorios_index")
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.force_login(self.user)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response.url)
        self.client.logout()
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response.url)
