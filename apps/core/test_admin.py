from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse


class AdminUsuariosTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.gerente = user_model.objects.create_user(
            username="gerente-admin",
            password="SenhaForte123!",
        )
        self.gerente.groups.add(Group.objects.get_or_create(name="Gerente")[0])
        self.funcionario_group = Group.objects.get_or_create(name="Funcionário")[0]
        self.client.force_login(self.gerente)

    def test_gerente_acessa_admin_e_recebe_formulario_de_usuario_restrito(self):
        inicio_admin = self.client.get(reverse("admin:index"))
        self.assertEqual(inicio_admin.status_code, 200)
        self.assertContains(inicio_admin, "Usuários")
        self.assertContains(inicio_admin, "Grupos")
        self.assertNotContains(inicio_admin, "Catálogo")
        self.assertNotEqual(
            self.client.get(reverse("admin:catalog_produto_changelist")).status_code,
            200,
        )
        self.assertContains(
            self.client.get(reverse("admin:auth_user_changelist")),
            "gerente-admin",
        )

        resposta = self.client.get(reverse("admin:auth_user_add"))
        self.assertEqual(resposta.status_code, 200)
        campos = resposta.context["adminform"].form.fields
        self.assertNotIn("is_staff", campos)
        self.assertNotIn("is_superuser", campos)
        self.assertNotIn("user_permissions", campos)
        self.assertEqual(
            set(campos["groups"].queryset.values_list("name", flat=True)),
            {"Gerente", "Funcionário"},
        )
        self.assertContains(resposta, "css/admin.css")

    def test_gerente_cria_usuario_funcionario_sem_permissoes_de_staff(self):
        resposta = self.client.post(reverse("admin:auth_user_add"), {
            "username": "novo-funcionario",
            "password1": "FuncionarioSeguro123!",
            "password2": "FuncionarioSeguro123!",
            "first_name": "Novo",
            "last_name": "Funcionário",
            "email": "novo@example.com",
            "is_active": "on",
            "groups": [self.funcionario_group.pk],
            "_save": "Salvar",
        })

        self.assertEqual(resposta.status_code, 302)
        criado = get_user_model().objects.get(username="novo-funcionario")
        self.assertTrue(criado.is_active)
        self.assertFalse(criado.is_staff)
        self.assertFalse(criado.is_superuser)
        self.assertTrue(criado.groups.filter(pk=self.funcionario_group.pk).exists())
        self.assertTrue(criado.check_password("FuncionarioSeguro123!"))

    def test_gerente_gerencia_grupos_de_perfil_sem_permissoes_arbitrarias(self):
        grupo = self.gerente.groups.get(name="Gerente")
        resposta_grupos = self.client.get(reverse("admin:auth_group_changelist"))
        self.assertEqual(resposta_grupos.status_code, 200)
        self.assertNotEqual(
            self.client.get(reverse("admin:core_registroauditoria_changelist")).status_code,
            200,
        )
        formulario_grupo = self.client.get(reverse("admin:auth_group_add"))
        campos_grupo = formulario_grupo.context["adminform"].form.fields
        self.assertEqual(set(campos_grupo), {"name"})

        resposta_criacao = self.client.post(reverse("admin:auth_group_add"), {
            "name": "Administrador",
            "_save": "Salvar",
        })
        self.assertEqual(resposta_criacao.status_code, 302)
        self.assertFalse(Group.objects.get(name="Administrador").permissions.exists())

        resposta_grupo_arbitrario = self.client.post(reverse("admin:auth_group_add"), {
            "name": "Acesso total",
            "_save": "Salvar",
        })
        self.assertEqual(resposta_grupo_arbitrario.status_code, 200)
        self.assertFalse(Group.objects.filter(name="Acesso total").exists())

        staff_user = get_user_model().objects.create_user(
            username="staff-protegido",
            password="SenhaForte123!",
            is_staff=True,
        )
        self.assertNotIn(
            staff_user,
            self.client.get(reverse("admin:auth_user_changelist")).context["cl"].result_list,
        )
        resposta_edicao = self.client.get(
            reverse("admin:auth_user_change", args=[staff_user.pk])
        )
        self.assertNotEqual(resposta_edicao.status_code, 200)
        self.assertEqual(grupo.name, "Gerente")

    def test_funcionario_comum_nao_acessa_admin(self):
        funcionario = get_user_model().objects.create_user(
            username="funcionario-admin",
            password="SenhaForte123!",
        )
        self.client.force_login(funcionario)

        resposta = self.client.get(reverse("admin:index"))

        self.assertNotEqual(resposta.status_code, 200)


class AdminPainelTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.gerente = user_model.objects.create_user(username="gerente-painel", password="SenhaForte123!")
        self.gerente.groups.add(Group.objects.get_or_create(name="Gerente")[0])
        self.superuser = user_model.objects.create_superuser(
            username="root-painel", password="SenhaForte123!", email="root@example.com"
        )

    def test_gerente_ve_indicadores_de_equipe_sem_dados_operacionais(self):
        self.client.force_login(self.gerente)
        resposta = self.client.get(reverse("admin:index"))

        self.assertContains(resposta, "Usuários ativos")
        self.assertContains(resposta, "Sem perfil")
        self.assertContains(resposta, "Novo usuário")
        self.assertNotContains(resposta, "Estoque baixo")
        self.assertNotContains(resposta, "Catálogo")

    def test_superusuario_ve_indicadores_operacionais(self):
        self.client.force_login(self.superuser)
        resposta = self.client.get(reverse("admin:index"))

        self.assertContains(resposta, "Pedidos hoje")
        self.assertContains(resposta, "Estoque baixo")
        self.assertContains(resposta, "Lotes vencendo")

    def test_listagens_do_admin_renderizam_para_superusuario(self):
        self.client.force_login(self.superuser)
        nomes = [
            "catalog_categoria", "catalog_produto", "catalog_kit", "catalog_fichabotanica",
            "customers_cliente", "deliveries_entrega", "sales_pedido",
            "inventory_lote", "inventory_movimentacaoestoque", "inventory_perdaestoque",
            "purchases_compra", "suppliers_fornecedor", "core_registroauditoria",
            "auth_user", "auth_group",
        ]
        for nome in nomes:
            with self.subTest(nome=nome):
                resposta = self.client.get(reverse(f"admin:{nome}_changelist"))
                self.assertEqual(resposta.status_code, 200)

    def test_pedidos_sao_somente_consulta_no_admin(self):
        self.client.force_login(self.superuser)
        resposta = self.client.get(reverse("admin:sales_pedido_add"))

        self.assertEqual(resposta.status_code, 403)
