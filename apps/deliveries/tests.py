from datetime import date, time

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from apps.core.models import RegistroAuditoria
from apps.customers.models import Cliente
from apps.sales.models import Pedido
from .models import Entrega


class EntregaManagementTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("admin", "admin@example.com", "pass")
        self.user = User.objects.create_user("user", password="pass")
        self.cliente = Cliente.objects.create(nome="Cliente Teste")
        self.pedido = Pedido.objects.create(cliente=self.cliente, atendente=self.user)
        self.entrega = Entrega.objects.create(
            pedido=self.pedido,
            cliente=self.cliente,
            endereco="Rua das Flores",
            data_entrega=date(2030, 5, 12),
            horario_entrega=time(10, 0),
        )

    def test_admin_can_make_valid_status_transition_and_audit_is_created(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("entrega_mudar_status", args=[self.entrega.pk]),
            {"status": "em_rota"},
        )
        self.assertRedirects(response, reverse("entrega_detalhe", args=[self.entrega.pk]))
        self.entrega.refresh_from_db()
        self.assertEqual(self.entrega.status, "em_rota")
        audit = RegistroAuditoria.objects.get(entidade="Entrega", entidade_id=str(self.entrega.pk))
        self.assertEqual(audit.usuario, self.admin)

    def test_invalid_transition_is_refused_without_audit(self):
        self.client.force_login(self.admin)
        self.client.post(
            reverse("entrega_mudar_status", args=[self.entrega.pk]),
            {"status": "entregue"},
        )
        self.entrega.refresh_from_db()
        self.assertEqual(self.entrega.status, "pendente")
        self.assertFalse(RegistroAuditoria.objects.filter(entidade="Entrega").exists())

    def test_common_user_can_read_and_change_own_delivery_status(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("entrega_detalhe", args=[self.entrega.pk])).status_code, 200)
        response = self.client.post(
            reverse("entrega_mudar_status", args=[self.entrega.pk]),
            {"status": "em_rota"},
        )
        self.assertEqual(response.status_code, 302)
        self.entrega.refresh_from_db()
        self.assertEqual(self.entrega.status, "em_rota")

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.get(reverse("entregas_lista"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response.url)

    def test_list_filters_by_status_date_and_client_or_order(self):
        self.client.force_login(self.user)
        response = self.client.get(
            reverse("entregas_lista"),
            {"status": "pendente", "inicio": "2030-05-01", "fim": "2030-05-31", "q": "Cliente Teste"},
        )
        self.assertContains(response, f"#{str(self.pedido.numero)[:8]}")
        response = self.client.get(reverse("entregas_lista"), {"q": str(self.pedido.numero)})
        self.assertContains(response, f"#{str(self.pedido.numero)[:8]}")
        response = self.client.get(reverse("entregas_lista"), {"inicio": "2030-06-01"})
        self.assertNotContains(response, f"#{str(self.pedido.numero)[:8]}")

    def test_funcionario_nao_ve_ou_altera_entrega_de_outro_atendente(self):
        outro_atendente = User.objects.create_user("outro-atendente", password="pass")
        outro_pedido = Pedido.objects.create(cliente=self.cliente, atendente=outro_atendente)
        outra_entrega = Entrega.objects.create(
            pedido=outro_pedido,
            cliente=self.cliente,
            endereco="Rua de outro atendente",
            data_entrega=date(2030, 5, 12),
            horario_entrega=time(11, 0),
        )
        self.client.force_login(self.user)

        resposta_lista = self.client.get(reverse("entregas_lista"))
        self.assertContains(resposta_lista, f"#{str(self.pedido.numero)[:8]}")
        self.assertNotContains(resposta_lista, f"#{str(outro_pedido.numero)[:8]}")
        self.assertEqual(
            self.client.get(reverse("entrega_detalhe", args=[outra_entrega.pk])).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                reverse("entrega_mudar_status", args=[outra_entrega.pk]),
                {"status": "em_rota"},
            ).status_code,
            404,
        )

    def test_formulario_lista_somente_pedidos_proprios_sem_entrega(self):
        pedido_sem_entrega = Pedido.objects.create(atendente=self.user)
        outro_atendente = User.objects.create_user("outro-atendente-form", password="pass")
        pedido_alheio = Pedido.objects.create(atendente=outro_atendente)
        self.client.force_login(self.user)

        resposta = self.client.get(reverse("entrega_criar"))
        pedidos = resposta.context["form"].fields["pedido"].queryset

        self.assertIn(pedido_sem_entrega, pedidos)
        self.assertNotIn(self.pedido, pedidos)
        self.assertNotIn(pedido_alheio, pedidos)
