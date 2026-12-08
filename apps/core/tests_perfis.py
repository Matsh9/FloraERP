from datetime import time, timedelta
from decimal import Decimal
from importlib import import_module

from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.models import Group
from django.apps import apps
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.catalog.models import Categoria, Produto
from apps.core.permissions import is_gerente, pedidos_visiveis
from apps.customers.models import Cliente
from apps.deliveries.models import Entrega
from apps.purchases.models import Compra
from apps.sales.models import Pedido
from apps.suppliers.models import Fornecedor


class PerfisTests(TestCase):
    def setUp(self):
        self.user_model = get_user_model()
        self.funcionario = self.user_model.objects.create_user(
            username="funcionario-perfil",
            password="SenhaForte123!",
            first_name="Funcionário",
        )
        self.gerente = self.user_model.objects.create_user(
            username="gerente-perfil",
            password="SenhaForte123!",
        )
        self.gerente.groups.add(Group.objects.get_or_create(name="Gerente")[0])
        self.funcionario.groups.add(Group.objects.get_or_create(name="Funcionário")[0])

    def test_is_gerente_reconhece_grupo_novo_e_legado(self):
        legado = self.user_model.objects.create_user("gerente-legado")
        legado.groups.add(Group.objects.get_or_create(name="Administrador")[0])

        self.assertTrue(is_gerente(self.gerente))
        self.assertTrue(is_gerente(legado))
        self.assertFalse(is_gerente(self.funcionario))

    def test_inicio_e_menu_sao_especificos_por_perfil(self):
        self.client.force_login(self.funcionario)
        inicio = self.client.get(reverse("inicio"))
        self.assertEqual(inicio.status_code, 200)
        self.assertContains(inicio, "Início")
        self.assertContains(inicio, "Frente de caixa")
        for item in ("Fornecedores", "Movimentações", "Relatórios", "Auditoria", "/admin/"):
            with self.subTest(item=item):
                self.assertNotContains(inicio, item)
        self.assertContains(inicio, "Funcionário")

        self.client.force_login(self.gerente)
        self.assertRedirects(self.client.get(reverse("inicio")), reverse("dashboard"))
        dashboard = self.client.get(reverse("dashboard"))
        self.assertEqual(dashboard.status_code, 200)
        self.assertContains(dashboard, "Fornecedores")
        self.assertContains(dashboard, "Relatórios")
        self.assertContains(dashboard, "Auditoria")
        self.assertContains(dashboard, "/admin/")
        self.assertContains(dashboard, "Gerente")
        for nome in ("fornecedores_lista", "relatorios_index", "estoque_movimentacoes"):
            with self.subTest(nome=nome):
                self.assertEqual(self.client.get(reverse(nome)).status_code, 200)

    def test_funcionario_e_redirecionado_do_dashboard_e_login_cai_em_inicio(self):
        self.client.force_login(self.funcionario)
        self.assertRedirects(self.client.get(reverse("dashboard")), reverse("inicio"))

        self.client.logout()
        response = self.client.post(reverse("login"), {
            "username": "funcionario-perfil",
            "password": "SenhaForte123!",
        })
        self.assertRedirects(response, reverse("inicio"))

    def test_inicio_exibe_apenas_vendas_e_entregas_do_atendente(self):
        cliente = Cliente.objects.create(nome="Cliente de início")
        hoje = timezone.now()
        pedido_proprio = Pedido.objects.create(
            atendente=self.funcionario,
            cliente=cliente,
            status="concluido",
            total=Decimal("125.50"),
            concluido_em=hoje,
        )
        pedido_alheio = Pedido.objects.create(
            atendente=self.gerente,
            status="concluido",
            total=Decimal("900.00"),
            concluido_em=hoje,
        )
        Entrega.objects.create(
            pedido=pedido_proprio,
            cliente=cliente,
            telefone="5511999999999",
            endereco="Rua das Flores",
            data_entrega=timezone.localdate() + timedelta(days=1),
            horario_entrega=time(10),
            status="pendente",
        )
        outro_cliente = Cliente.objects.create(nome="Outro cliente")
        Entrega.objects.create(
            pedido=pedido_alheio,
            cliente=outro_cliente,
            telefone="5511888888888",
            endereco="Rua das Plantas",
            data_entrega=timezone.localdate() + timedelta(days=1),
            horario_entrega=time(11),
            status="em_rota",
        )

        self.client.force_login(self.funcionario)
        response = self.client.get(reverse("inicio"))

        self.assertEqual(response.context["vendas_hoje_count"], 1)
        self.assertEqual(response.context["vendas_hoje_total"], Decimal("125.50"))
        self.assertEqual(response.context["entregas_pendentes"], 1)
        self.assertEqual(list(response.context["ultimas_vendas"]), [pedido_proprio])
        self.assertContains(response, str(pedido_proprio.numero)[:8])
        self.assertNotContains(response, str(pedido_alheio.numero)[:8])

    def test_matriz_de_permissoes_do_funcionario(self):
        categoria = Categoria.objects.create(nome="Perfil", slug="perfil")
        produto = Produto.objects.create(
            nome="Produto de perfil",
            sku="PERFIL-01",
            categoria=categoria,
            preco_venda=Decimal("10.00"),
        )
        fornecedor = Fornecedor.objects.create(razao_social="Fornecedor de perfil")
        compra = Compra.objects.create(fornecedor=fornecedor)
        cliente = Cliente.objects.create(nome="Cliente de perfil")
        pedido_com_entrega = Pedido.objects.create(atendente=self.funcionario, cliente=cliente)
        entrega = Entrega.objects.create(
            pedido=pedido_com_entrega,
            cliente=cliente,
            telefone="5511999999999",
            endereco="Rua das Flores",
            data_entrega=timezone.localdate() + timedelta(days=1),
            horario_entrega=time(10),
        )
        permitidas = (
            "inicio",
            "vendas_pdv",
            "pedido_personalizado_novo",
            "vendas_historico",
            "clientes_lista",
            "cliente_criar",
            "cliente_editar",
            "catalogo_lista",
            "produto_detalhe",
            "produto_criar",
            "produto_editar",
            "estoque_alertas",
            "estoque_lotes",
            "estoque_perda",
            "compras_lista",
            "compra_detalhe",
            "entregas_lista",
            "entrega_criar",
            "entrega_editar",
            "pesquisa_global",
        )
        parametros = {
            "compra_detalhe": compra.pk,
            "cliente_editar": cliente.pk,
            "produto_detalhe": produto.pk,
            "produto_editar": produto.pk,
            "entrega_editar": entrega.pk,
        }
        self.client.force_login(self.funcionario)
        for nome in permitidas:
            with self.subTest(nome=nome):
                args = [parametros[nome]] if nome in parametros else []
                response = self.client.get(reverse(nome, args=args))
                self.assertEqual(response.status_code, 200)

        proibidas = (
            "fornecedores_lista",
            "fornecedor_criar",
            "fornecedor_detalhe",
            "compra_criar",
            "estoque_lote_entrada",
            "estoque_movimentacoes",
            "relatorios_index",
            "historico_auditoria",
        )
        for nome in proibidas:
            with self.subTest(nome=nome):
                args = [fornecedor.pk] if nome == "fornecedor_detalhe" else []
                self.assertEqual(self.client.get(reverse(nome, args=args)).status_code, 403)
        self.assertEqual(
            self.client.post(reverse("produto_arquivar", args=[produto.pk])).status_code,
            403,
        )

    def test_pedidos_visiveis_restringem_funcionario_e_liberam_gerente(self):
        proprio = Pedido.objects.create(atendente=self.funcionario)
        alheio = Pedido.objects.create(atendente=self.gerente)

        self.assertEqual(list(pedidos_visiveis(self.funcionario)), [proprio])
        self.assertCountEqual(pedidos_visiveis(self.gerente), [proprio, alheio])

    def test_seed_demo_cria_usuario_e_nao_redefine_senha_existente(self):
        call_command("seed_demo", verbosity=0)
        roberto = self.user_model.objects.get(username="roberto")
        self.assertEqual(roberto.first_name, "Roberto")
        self.assertFalse(roberto.is_staff)
        self.assertFalse(roberto.is_superuser)
        self.assertTrue(roberto.is_active)
        self.assertTrue(roberto.groups.filter(name="Funcionário").exists())
        self.assertIsNotNone(authenticate(username="roberto", password="Roberto@1234"))
        self.assertTrue(Group.objects.filter(name="Gerente").exists())

        roberto.set_password("SenhaAlterada123!")
        roberto.save(update_fields=["password"])
        call_command("seed_demo", verbosity=0)
        roberto.refresh_from_db()
        self.assertTrue(roberto.check_password("SenhaAlterada123!"))
        self.assertEqual(self.user_model.objects.filter(username="roberto").count(), 1)

    def test_migracao_de_grupos_e_idempotente(self):
        migracao = import_module("apps.core.migrations.0004_criar_grupos_gerente_funcionario")
        migracao.criar_grupos(apps, None)
        migracao.criar_grupos(apps, None)

        self.assertEqual(Group.objects.filter(name__in=["Gerente", "Funcionário"]).count(), 2)
