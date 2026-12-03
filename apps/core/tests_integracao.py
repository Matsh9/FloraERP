from contextvars import Context
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.http import HttpResponse
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.catalog.models import Categoria, Produto
from apps.core.models import RegistroAuditoria
from apps.core.middleware import AuditoriaRequisicaoMiddleware
from apps.inventory.models import Lote
from apps.purchases.models import Compra, ItemCompra
from apps.purchases.services import receber_compra
from apps.sales.models import Pedido
from apps.sales.services import cancelar_pedido, concluir_pedido
from apps.suppliers.models import Fornecedor


class FluxoIntegradoCompraEstoqueVendaAuditoriaTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_superuser(
            username="integracao-admin",
            email="integracao@example.com",
            password="SenhaForte123!",
        )
        self.fornecedor = Fornecedor.objects.create(razao_social="Fornecedor Integrado")
        self.categoria = Categoria.objects.create(nome="Flores", slug="flores-integracao")
        self.produto = Produto.objects.create(
            nome="Orquídea", sku="ORQ-INT-01", categoria=self.categoria,
            preco_venda=Decimal("35.00"), custo_aquisicao=Decimal("12.00"),
        )
        self.compra = Compra.objects.create(fornecedor=self.fornecedor, usuario=self.admin)
        ItemCompra.objects.create(
            compra=self.compra, produto=self.produto, quantidade=Decimal("8"),
            custo_unitario=Decimal("12.00"), codigo_lote="ORQ-LOTE-INT",
            data_validade=timezone.localdate() + timedelta(days=90),
        )

    def test_compra_recebida_vira_lote_vendido_e_estornado_com_rastreabilidade(self):
        receber_compra(self.compra, self.admin)
        self.produto.refresh_from_db()
        self.assertEqual(self.produto.estoque, Decimal("8"))
        lote = Lote.objects.get(produto=self.produto, codigo="ORQ-LOTE-INT")

        pedido = Pedido.objects.create(atendente=self.admin)
        concluir_pedido(
            pedido,
            [{"produto_id": self.produto.pk, "quantidade": "3"}],
            "pix", Decimal("0"), self.admin,
        )
        lote.refresh_from_db()
        self.produto.refresh_from_db()
        self.assertEqual(lote.quantidade_disponivel, Decimal("5"))
        self.assertEqual(self.produto.estoque, Decimal("5"))
        self.assertEqual(pedido.itens.get().alocacoes_lote.get().lote, lote)

        cancelar_pedido(pedido, self.admin, "Cancelamento de teste integrado")
        lote.refresh_from_db()
        self.produto.refresh_from_db()
        pedido.refresh_from_db()
        self.assertEqual(pedido.status, "cancelado")
        self.assertEqual(lote.quantidade_disponivel, Decimal("8"))
        self.assertEqual(self.produto.estoque, Decimal("8"))
        self.assertTrue(RegistroAuditoria.objects.filter(
            entidade="Compra", entidade_id=str(self.compra.pk), acao="compra_recebida"
        ).exists())
        self.assertTrue(RegistroAuditoria.objects.filter(
            entidade="Pedido", entidade_id=str(pedido.pk), acao="Pedido cancelado"
        ).exists())

    def test_validacao_de_fornecedor_rejeita_cnpj_invalido(self):
        fornecedor = Fornecedor(razao_social="Fornecedor inválido", cnpj="00.000.000/0000-00")
        with self.assertRaises(ValidationError):
            fornecedor.full_clean()

    def test_operacao_com_desconto_invalido_nao_cria_itens_nem_altera_estoque(self):
        receber_compra(self.compra, self.admin)
        pedido = Pedido.objects.create(atendente=self.admin)
        with self.assertRaises(ValidationError):
            concluir_pedido(
                pedido,
                [{"produto_id": self.produto.pk, "quantidade": "2"}],
                "pix", "valor-invalido", self.admin,
            )
        self.produto.refresh_from_db()
        self.assertEqual(self.produto.estoque, Decimal("8"))
        self.assertFalse(pedido.itens.exists())


class AuditoriaAcessoTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_superuser("audit-admin", "audit@example.com", "SenhaForte123!")
        self.user = User.objects.create_user("audit-user", password="SenhaForte123!")
        categoria = Categoria.objects.create(nome="Plantas auditoria", slug="plantas-auditoria")
        self.produto = Produto.objects.create(
            nome="Samambaia", sku="SAM-AUD-01", categoria=categoria,
            preco_venda=Decimal("20.00"),
        )

    def test_operacao_mutavel_sem_evento_especifico_e_auditada(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse("produto_arquivar", args=[self.produto.pk]))
        self.assertEqual(response.status_code, 302)
        registro = RegistroAuditoria.objects.get(
            usuario=self.admin, entidade="Requisição", caminho=f"/catalogo/{self.produto.pk}/arquivar/"
        )
        self.assertEqual(registro.metodo, "POST")
        self.assertEqual(registro.status_http, 302)
        self.produto.refresh_from_db()
        self.assertFalse(self.produto.ativo)

    def test_historico_de_auditoria_e_restrito_a_administradores(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("historico_auditoria")).status_code, 200)
        self.client.force_login(self.user)
        response = self.client.get(reverse("historico_auditoria"))
        self.assertEqual(response.status_code, 302)


class AuditoriaRequisicaoMiddlewareTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="middleware-audit-user",
            password="SenhaForte123!",
        )

    def test_evento_de_outra_requisicao_nao_suprime_auditoria_atual(self):
        request = RequestFactory().post("/operacao/")
        request.user = self.user

        def responder(requisicao):
            Context().run(
                lambda: RegistroAuditoria.objects.create(
                    usuario=self.user,
                    acao="Evento de requisição concorrente",
                    entidade="Teste",
                )
            )
            requisicao._audit_success = True
            return HttpResponse(status=302)

        middleware = AuditoriaRequisicaoMiddleware(responder)
        middleware(request)

        self.assertTrue(
            RegistroAuditoria.objects.filter(
                usuario=self.user,
                entidade="Requisição",
                caminho="/operacao/",
                metodo="POST",
            ).exists()
        )

    def test_evento_detalhado_nao_gera_duplicata(self):
        request = RequestFactory().post("/operacao/")
        request.user = self.user

        def responder(requisicao):
            RegistroAuditoria.objects.create(
                usuario=self.user,
                acao="Evento detalhado",
                entidade="Teste",
            )
            requisicao._audit_success = True
            return HttpResponse(status=302)

        middleware = AuditoriaRequisicaoMiddleware(responder)
        middleware(request)

        self.assertEqual(RegistroAuditoria.objects.count(), 1)
        self.assertFalse(
            RegistroAuditoria.objects.filter(entidade="Requisição").exists()
        )

