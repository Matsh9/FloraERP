from django.contrib.auth import get_user_model
from django.test import TestCase


class TopbarTests(TestCase):
    def test_login_nao_mostra_barra_de_pesquisa_nem_sidebar(self):
        response = self.client.get("/accounts/login/")

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "global-search")
        self.assertNotContains(response, 'class="topbar"')
        self.assertNotContains(response, 'class="sidebar"')

    def test_usuario_autenticado_ve_barra_de_pesquisa(self):
        user = get_user_model().objects.create_user(
            username="layout-test",
            password="StrongPass123!",
        )
        self.client.force_login(user)

        response = self.client.get("/inicio/")

        self.assertContains(response, "global-search")
