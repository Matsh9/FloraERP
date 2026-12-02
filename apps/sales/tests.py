from decimal import Decimal
from urllib.parse import parse_qs, urlparse

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from apps.catalog.models import Categoria, FichaBotanica, ItemKit, Kit, Produto
from apps.core.models import RegistroAuditoria
from apps.core.utils import normalizar_telefone
from apps.customers.models import Cliente
from .models import HistoricoStatusPedido, ItemPedido, Pedido, Pagamento
from apps.inventory.models import Lote
from .services import alterar_status_pedido, concluir_pedido, registrar_status_inicial


class NormalizarTelefoneTests(TestCase):
    def test_normaliza_formatos_nacionais_e_internacional(self):
        casos = [
            ("1198765432", "551198765432"),
            ("11987654321", "5511987654321"),
            ("551198765432", "551198765432"),
            ("5511987654321", "5511987654321"),
            ("+1 (202) 555-0123", "12025550123"),
        ]
        for telefone, esperado in casos:
            with self.subTest(telefone=telefone):
                self.assertEqual(normalizar_telefone(telefone), esperado)

    def test_numero_invalido_retorna_none(self):
        self.assertIsNone(normalizar_telefone("12345"))


class GuiaWhatsappTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="atendente", password="senha123")
        self.client.force_login(self.user)
        self.categoria = Categoria.objects.create(nome="Plantas", slug="plantas")
        self.cliente = Cliente.objects.create(
            nome="Ana",
            telefone="(11) 98765-4321",
        )
        self.produto = Produto.objects.create(
            nome="Rosa",
            sku="ROS-GUIA",
            categoria=self.categoria,
            preco_venda=Decimal("50.00"),
        )
        FichaBotanica.objects.create(
            produto=self.produto,
            iluminacao="Luz indireta",
            rega="Regar semanalmente",
            temperatura="18 a 25 C",
            cuidados_especiais="Evitar sol forte",
        )

    def criar_pedido(self, *, status="concluido", cliente=None):
        return Pedido.objects.create(
            cliente=self.cliente if cliente is None else cliente,
            status=status,
        )

    def adicionar_produto(self, pedido, produto, nome=None):
        return ItemPedido.objects.create(
            pedido=pedido,
            produto=produto,
            nome_item=nome or produto.nome,
            quantidade=Decimal("1"),
            preco_unitario=Decimal("50.00"),
            total=Decimal("50.00"),
        )

    def disparar_guia(self, pedido):
        return self.client.post(reverse("venda_guia_whatsapp", args=[pedido.pk]))

    def test_recusa_venda_sem_cliente_ou_nao_concluida(self):
        sem_cliente = Pedido.objects.create(status="concluido")
        nao_concluida = self.criar_pedido(status="aberto")

        for pedido in (sem_cliente, nao_concluida):
            with self.subTest(pedido=pedido.pk):
                response = self.disparar_guia(pedido)
                self.assertRedirects(
                    response,
                    reverse("venda_detalhe", args=[pedido.pk]),
                    fetch_redirect_response=False,
                )
                pedido.refresh_from_db()
                self.assertIsNone(pedido.guia_whatsapp_em)
        self.assertFalse(RegistroAuditoria.objects.exists())

    def test_produto_sem_ficha_fica_fora_da_mensagem(self):
        pedido = self.criar_pedido()
        self.adicionar_produto(pedido, self.produto)
        sem_ficha = Produto.objects.create(
            nome="Samambaia",
            sku="SAM-GUIA",
            categoria=self.categoria,
            preco_venda=Decimal("30.00"),
        )
        self.adicionar_produto(pedido, sem_ficha)

        response = self.disparar_guia(pedido)
        mensagem = parse_qs(urlparse(response["Location"]).query)["text"][0]

        self.assertIn("Rosa", mensagem)
        self.assertIn("temperatura: 18 a 25 C", mensagem)
        self.assertNotIn("Samambaia", mensagem)

    def test_componentes_de_kit_entram_na_mensagem(self):
        pedido = self.criar_pedido()
        kit = Kit.objects.create(nome="Kit jardim", preco_venda=Decimal("80.00"))
        componente = Produto.objects.create(
            nome="Jiboia",
            sku="JIB-GUIA",
            categoria=self.categoria,
            preco_venda=Decimal("30.00"),
        )
        FichaBotanica.objects.create(
            produto=componente,
            iluminacao="Meia-sombra",
            rega="Manter úmido",
            temperatura="20 a 28 C",
            cuidados_especiais="Sem encharcar",
        )
        ItemKit.objects.create(kit=kit, produto=componente, quantidade=Decimal("1"))
        ItemPedido.objects.create(
            pedido=pedido,
            kit=kit,
            nome_item=kit.nome,
            quantidade=Decimal("1"),
            preco_unitario=Decimal("80.00"),
            total=Decimal("80.00"),
        )

        response = self.disparar_guia(pedido)
        mensagem = parse_qs(urlparse(response["Location"]).query)["text"][0]

        self.assertIn("Jiboia", mensagem)
        self.assertIn("iluminação: Meia-sombra", mensagem)

    def test_registra_data_auditoria_e_redireciona_com_telefone_normalizado(self):
        pedido = self.criar_pedido()
        self.adicionar_produto(pedido, self.produto)

        response = self.disparar_guia(pedido)

        pedido.refresh_from_db()
        self.assertIsNotNone(pedido.guia_whatsapp_em)
        self.assertTrue(response["Location"].startswith("https://wa.me/5511987654321?"))
        auditoria = RegistroAuditoria.objects.get(entidade="Pedido", entidade_id=str(pedido.pk))
        self.assertEqual(auditoria.usuario, self.user)
        self.assertEqual(auditoria.acao, "Guia de cuidados aberto via WhatsApp")


class PagamentoManagementTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="atendente", password="senha123")
        self.categoria = Categoria.objects.create(nome="Flores", slug="flores")
        self.produto = Produto.objects.create(
            nome="Rosa",
            sku="ROS-001",
            categoria=self.categoria,
            preco_venda=Decimal("50.00"),
            estoque=10,
            ativo=True,
        )
        from django.utils import timezone
        Lote.objects.create(produto=self.produto, codigo="TESTE-001", quantidade_inicial=10,
            quantidade_disponivel=10, data_entrada=timezone.localdate(), custo_unitario=8, legado=True)

    def test_pedido_calcula_totais_baseados_nos_pagamentos(self):
        pedido = Pedido.objects.create(total=Decimal("80.00"))
        Pagamento.objects.create(pedido=pedido, forma="pix", valor=Decimal("50.00"))
        Pagamento.objects.create(pedido=pedido, forma="dinheiro", valor=Decimal("30.00"))

        self.assertEqual(pedido.total_pago, Decimal("80.00"))
        self.assertEqual(pedido.valor_restante, Decimal("0.00"))
        self.assertTrue(pedido.esta_pago)

    def test_concluir_pedido_aceita_pagamentos_mistos(self):
        pedido = Pedido.objects.create(atendente=self.user)

        concluir_pedido(
            pedido,
            [{"produto_id": self.produto.pk, "quantidade": Decimal("2")}],
            "misto",
            Decimal("0"),
            self.user,
            pagamentos=[
                {"forma": "pix", "valor": Decimal("40.00")},
                {"forma": "dinheiro", "valor": Decimal("60.00")},
            ],
        )

        pedido.refresh_from_db()
        self.assertEqual(pedido.forma_pagamento, "misto")
        self.assertEqual(pedido.total_pago, Decimal("100.00"))
        self.assertEqual(pedido.pagamentos.count(), 2)
        historico = pedido.historicos_status.get()
        self.assertEqual((historico.status_anterior, historico.status_novo), ("aberto", "concluido"))


class PedidoStatusHistoryTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="status-user", password="senha123")
        self.pedido = Pedido.objects.create(atendente=self.user)

    def test_initial_status_is_recorded(self):
        registrar_status_inicial(self.pedido, self.user)
        historico = self.pedido.historicos_status.get()
        self.assertEqual(historico.status_anterior, "")
        self.assertEqual(historico.status_novo, "aberto")
        self.assertEqual(historico.usuario, self.user)

    def test_valid_transition_records_history_and_updates_order(self):
        alterar_status_pedido(self.pedido, "concluido", self.user, "Venda concluída.")
        self.pedido.refresh_from_db()
        historico = self.pedido.historicos_status.get()
        self.assertEqual(self.pedido.status, "concluido")
        self.assertEqual(historico.status_anterior, "aberto")
        self.assertEqual(historico.status_novo, "concluido")
        self.assertEqual(historico.observacao, "Venda concluída.")

    def test_invalid_transition_does_not_update_or_record(self):
        with self.assertRaises(ValidationError):
            alterar_status_pedido(self.pedido, "invalido", self.user)
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.status, "aberto")
        self.assertFalse(HistoricoStatusPedido.objects.filter(pedido=self.pedido).exists())

    def test_order_list_filters_by_status(self):
        concluido = Pedido.objects.create(status="concluido")
        self.client.force_login(self.user)
        response = self.client.get(reverse("vendas_historico"), {"status": "concluido"})
        self.assertContains(response, f"#{str(concluido.numero)[:8]}")
        self.assertNotContains(response, f"#{str(self.pedido.numero)[:8]}")

    def test_order_detail_displays_status_timeline(self):
        alterar_status_pedido(self.pedido, "concluido", self.user)
        self.client.force_login(self.user)
        response = self.client.get(reverse("venda_detalhe", args=[self.pedido.pk]))
        self.assertContains(response, "Histórico de status")
        self.assertContains(response, "Aberto → Concluído")
        self.assertContains(response, self.user.username)
