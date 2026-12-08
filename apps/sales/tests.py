from decimal import Decimal
from datetime import time, timedelta
from urllib.parse import parse_qs, urlparse
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.catalog.models import Categoria, FichaBotanica, ItemKit, Kit, Produto
from apps.core.models import RegistroAuditoria
from apps.core.utils import normalizar_telefone
from apps.customers.models import Cliente
from .models import HistoricoStatusPedido, ItemPedido, Pedido, Pagamento
from apps.deliveries.models import Entrega
from apps.inventory.models import Lote, MovimentacaoEstoque
from apps.inventory.services import devolver_ao_lote
from .services import alterar_status_pedido, cancelar_pedido, concluir_pedido, registrar_status_inicial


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
            atendente=self.user,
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
        sem_cliente = Pedido.objects.create(status="concluido", atendente=self.user)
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

    def test_concluir_pedido_com_total_zero_nao_exige_pagamento(self):
        pedido = Pedido.objects.create(atendente=self.user)

        concluir_pedido(
            pedido,
            [{"produto_id": self.produto.pk, "quantidade": Decimal("1")}],
            "pix",
            Decimal("50.00"),
            self.user,
        )

        pedido.refresh_from_db()
        self.produto.refresh_from_db()
        self.assertEqual(pedido.total, Decimal("0.00"))
        self.assertEqual(pedido.status, "concluido")
        self.assertEqual(pedido.forma_pagamento, "")
        self.assertFalse(pedido.pagamentos.exists())
        self.assertEqual(self.produto.estoque, Decimal("9"))

    def test_concluir_pedido_com_total_zero_rejeita_pagamento_positivo(self):
        pedido = Pedido.objects.create(atendente=self.user)

        with self.assertRaises(ValidationError):
            concluir_pedido(
                pedido,
                [{"produto_id": self.produto.pk, "quantidade": Decimal("1")}],
                "pix",
                Decimal("50.00"),
                self.user,
                pagamentos=[{"forma": "pix", "valor": Decimal("0.01")}],
            )

        self.assertFalse(pedido.itens.exists())

    def test_concluir_pedido_misto_sem_lista_pagamentos_levanta_erro(self):
        pedido = Pedido.objects.create(atendente=self.user)

        with self.assertRaises(ValidationError):
            concluir_pedido(
                pedido,
                [{"produto_id": self.produto.pk, "quantidade": Decimal("1")}],
                "misto",
                Decimal("0"),
                self.user,
            )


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
        concluido = Pedido.objects.create(status="concluido", atendente=self.user)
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

    def test_historico_ignora_data_inicio_invalida(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("vendas_historico"), {"inicio": "abc"})
        self.assertEqual(response.status_code, 200)

    def test_entregas_lista_ignora_data_inicio_invalida(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("entregas_lista"), {"inicio": "abc"})
        self.assertEqual(response.status_code, 200)


class PedidoCancellationTests(TestCase):
    def setUp(self):
        self.User = get_user_model()
        self.admin = self.User.objects.create_superuser("cancel-admin", "admin@example.com", "senha123")
        self.user = self.User.objects.create_user("cancel-user", password="senha123")
        self.grupo_admin = Group.objects.create(name="Administrador")
        self.categoria = Categoria.objects.create(nome="Flores", slug="cancelamento")

    def produto_com_lotes(self, nome, sku, estoque, saldos):
        produto = Produto.objects.create(
            nome=nome,
            sku=sku,
            categoria=self.categoria,
            preco_venda=Decimal("10.00"),
            estoque=estoque,
            ativo=True,
        )
        lotes = []
        for indice, saldo in enumerate(saldos, start=1):
            lotes.append(Lote.objects.create(
                produto=produto,
                codigo=f"{sku}-{indice}",
                quantidade_inicial=saldo,
                quantidade_disponivel=saldo,
                data_entrada=timezone.localdate(),
                custo_unitario=Decimal("2.00"),
                legado=True,
            ))
        return produto, lotes

    def criar_venda(self, linhas, usuario=None):
        pedido = Pedido.objects.create(atendente=usuario or self.admin)
        concluir_pedido(pedido, linhas, "pix", Decimal("0"), usuario or self.admin)
        pedido.refresh_from_db()
        return pedido

    def test_refund_restores_product_each_lot_payment_and_audit(self):
        produto, lotes = self.produto_com_lotes("Rosa", "EST-ROSA", 10, [4, 6])
        pedido = self.criar_venda([{"produto_id": produto.pk, "quantidade": 5}])
        cancelar_pedido(pedido, self.admin, "Cliente desistiu")

        produto.refresh_from_db()
        for lote in lotes:
            lote.refresh_from_db()
        pedido.refresh_from_db()
        pagamento = pedido.pagamentos.get()
        self.assertEqual(produto.estoque, Decimal("10"))
        self.assertEqual([lote.quantidade_disponivel for lote in lotes], [Decimal("4"), Decimal("6")])
        self.assertIsNotNone(pagamento.estornado_em)
        self.assertEqual(pedido.total_pago, Decimal("0"))
        self.assertEqual(pedido.motivo_cancelamento, "Cliente desistiu")
        self.assertEqual(pedido.cancelado_por, self.admin)
        movimentos = MovimentacaoEstoque.objects.filter(tipo="estorno", referencia=str(pedido.numero))
        self.assertEqual(movimentos.count(), 2)
        self.assertEqual(set(movimentos.values_list("observacao", flat=True)), {f"Estorno do pedido #{str(pedido.numero)[:8]}"})
        auditoria = RegistroAuditoria.objects.get(entidade="Pedido", entidade_id=str(pedido.pk), acao="Pedido cancelado")
        self.assertEqual(auditoria.usuario, self.admin)
        self.assertIn("Cliente desistiu", auditoria.detalhes)

    def test_refund_restores_kit_components(self):
        produto_a, lotes_a = self.produto_com_lotes("Samambaia", "EST-SAM", 10, [10])
        produto_b, lotes_b = self.produto_com_lotes("Jiboia", "EST-JIB", 12, [12])
        kit = Kit.objects.create(nome="Kit verde", preco_venda=Decimal("25.00"))
        ItemKit.objects.create(kit=kit, produto=produto_a, quantidade=Decimal("2"))
        ItemKit.objects.create(kit=kit, produto=produto_b, quantidade=Decimal("3"))
        pedido = self.criar_venda([{"kit_id": kit.pk, "quantidade": 2}])

        cancelar_pedido(pedido, self.admin, "Estorno de kit")

        produto_a.refresh_from_db()
        produto_b.refresh_from_db()
        lotes_a[0].refresh_from_db()
        lotes_b[0].refresh_from_db()
        self.assertEqual((produto_a.estoque, produto_b.estoque), (Decimal("10"), Decimal("12")))
        self.assertEqual((lotes_a[0].quantidade_disponivel, lotes_b[0].quantidade_disponivel), (Decimal("10"), Decimal("12")))

    def test_second_cancellation_and_empty_reason_are_rejected(self):
        produto, _ = self.produto_com_lotes("Orquídea", "EST-ORQ", 5, [5])
        pedido = self.criar_venda([{"produto_id": produto.pk, "quantidade": 1}])
        with self.assertRaises(ValidationError):
            cancelar_pedido(pedido, self.admin, " ")
        cancelar_pedido(pedido, self.admin, "Motivo válido")
        produto.refresh_from_db()
        estoque_apos_estorno = produto.estoque
        with self.assertRaises(ValidationError):
            cancelar_pedido(pedido, self.admin, "Segundo cancelamento")
        produto.refresh_from_db()
        self.assertEqual(produto.estoque, estoque_apos_estorno)

    def test_employee_can_cancel_own_sale_but_cannot_access_another_sale(self):
        pedido_proprio = Pedido.objects.create(status="concluido", atendente=self.user)
        pedido_alheio = Pedido.objects.create(status="concluido", atendente=self.admin)
        response = self.client.post(reverse("venda_cancelar", args=[pedido_proprio.pk]), {"motivo": "teste"})
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response.url)

        self.client.force_login(self.user)
        response = self.client.post(reverse("venda_cancelar", args=[pedido_proprio.pk]), {"motivo": "teste"})
        self.assertRedirects(response, reverse("venda_detalhe", args=[pedido_proprio.pk]), fetch_redirect_response=False)
        pedido_proprio.refresh_from_db()
        self.assertEqual(pedido_proprio.status, "cancelado")
        self.assertTrue(RegistroAuditoria.objects.filter(entidade_id=str(pedido_proprio.pk), acao="Pedido cancelado").exists())

        response = self.client.post(reverse("venda_cancelar", args=[pedido_alheio.pk]), {"motivo": "teste"})
        self.assertEqual(response.status_code, 404)

    def test_administrator_group_can_cancel_open_order_and_delivery(self):
        cliente = Cliente.objects.create(nome="Cliente entrega")
        pedido = Pedido.objects.create(cliente=cliente, status="aberto")
        entrega = Entrega.objects.create(
            pedido=pedido,
            cliente=cliente,
            telefone="5511999999999",
            endereco="Rua das Flores",
            data_entrega=timezone.localdate() + timedelta(days=1),
            horario_entrega=time(10, 0),
            status="em_rota",
        )
        self.user.groups.add(self.grupo_admin)
        self.client.force_login(self.user)
        response = self.client.post(reverse("venda_cancelar", args=[pedido.pk]), {"motivo": "Pedido aberto cancelado"})
        self.assertRedirects(response, reverse("venda_detalhe", args=[pedido.pk]), fetch_redirect_response=False)
        pedido.refresh_from_db()
        entrega.refresh_from_db()
        self.assertEqual(pedido.status, "cancelado")
        self.assertEqual(entrega.status, "cancelada")
        self.assertEqual(MovimentacaoEstoque.objects.filter(referencia=str(pedido.numero)).count(), 0)

    def test_failure_during_refund_rolls_back_all_changes(self):
        produto, lotes = self.produto_com_lotes("Lírio", "EST-LIR", 10, [4, 6])
        pedido = self.criar_venda([{"produto_id": produto.pk, "quantidade": 5}])
        produto.refresh_from_db()
        for lote in lotes:
            lote.refresh_from_db()
        saldos_antes = [lote.quantidade_disponivel for lote in lotes]
        original_devolver = devolver_ao_lote
        chamadas = 0

        def falhar_na_segunda_devolucao(*args, **kwargs):
            nonlocal chamadas
            chamadas += 1
            if chamadas == 2:
                raise ValidationError("Falha simulada no estorno.")
            return original_devolver(*args, **kwargs)

        with patch("apps.sales.services.devolver_ao_lote", side_effect=falhar_na_segunda_devolucao):
            with self.assertRaises(ValidationError):
                cancelar_pedido(pedido, self.admin, "Falha transacional")

        produto.refresh_from_db()
        pedido.refresh_from_db()
        for lote in lotes:
            lote.refresh_from_db()
        self.assertEqual(produto.estoque, Decimal("5"))
        self.assertEqual([lote.quantidade_disponivel for lote in lotes], saldos_antes)
        self.assertEqual(pedido.status, "concluido")
        self.assertFalse(pedido.pagamentos.filter(estornado_em__isnull=False).exists())
        self.assertFalse(RegistroAuditoria.objects.filter(entidade_id=str(pedido.pk), acao="Pedido cancelado").exists())


class PdvFiltroLotesTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="pdv-user", password="senha123")
        self.client.force_login(self.user)
        self.categoria = Categoria.objects.create(nome="PDV", slug="pdv")

    def test_pdv_nao_lista_produto_com_saldo_apenas_em_lote_vencido(self):
        produto = Produto.objects.create(
            nome="Produto com lote inválido",
            sku="PDV-INV-001",
            categoria=self.categoria,
            preco_venda=Decimal("20.00"),
            estoque=Decimal("5"),
            ativo=True,
        )
        hoje = timezone.localdate()
        Lote.objects.create(
            produto=produto,
            codigo="PDV-LOTE-VENC",
            quantidade_inicial=Decimal("5"),
            quantidade_disponivel=Decimal("5"),
            data_entrada=hoje - timedelta(days=30),
            data_validade=hoje - timedelta(days=1),
            custo_unitario=Decimal("5.00"),
            legado=True,
        )
        Lote.objects.create(
            produto=produto,
            codigo="PDV-LOTE-VALIDO-ZERO",
            quantidade_inicial=Decimal("1"),
            quantidade_disponivel=Decimal("0"),
            data_entrada=hoje - timedelta(days=5),
            data_validade=hoje + timedelta(days=30),
            custo_unitario=Decimal("5.00"),
            legado=True,
        )

        response = self.client.get(reverse("vendas_pdv"))

        self.assertEqual(response.status_code, 200)
        self.assertNotIn(produto, list(response.context["produtos"]))


class PedidoAccessScopeTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.funcionario = User.objects.create_user("atendente-escopo", password="senha123")
        self.outro_atendente = User.objects.create_user("outro-escopo", password="senha123")
        self.proprio = Pedido.objects.create(atendente=self.funcionario, status="concluido")
        self.alheio = Pedido.objects.create(atendente=self.outro_atendente, status="concluido")
        self.client.force_login(self.funcionario)

    def test_historico_lista_somente_vendas_do_atendente(self):
        response = self.client.get(reverse("vendas_historico"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, str(self.proprio.numero)[:8])
        self.assertNotContains(response, str(self.alheio.numero)[:8])

    def test_endpoints_de_venda_alheia_retornam_404(self):
        consultas = (
            self.client.get(reverse("venda_detalhe", args=[self.alheio.pk])),
            self.client.get(reverse("venda_comprovante", args=[self.alheio.pk])),
            self.client.post(reverse("venda_guia_whatsapp", args=[self.alheio.pk])),
            self.client.post(reverse("venda_pagamento", args=[self.alheio.pk]), {}),
            self.client.post(reverse("venda_cancelar", args=[self.alheio.pk]), {"motivo": "teste"}),
        )

        self.assertEqual([response.status_code for response in consultas], [404] * len(consultas))
        self.assertEqual(
            self.client.get(reverse("venda_detalhe", args=[self.proprio.pk])).status_code,
            200,
        )
