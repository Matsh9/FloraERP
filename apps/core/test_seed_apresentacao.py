from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db.models import F
from django.test import TestCase

from apps.catalog.models import Produto
from apps.deliveries.models import Entrega
from apps.inventory.models import Lote
from apps.sales.models import Pedido


class SeedApresentacaoTests(TestCase):
    def test_popula_dados_consistentes_e_nao_duplica(self):
        saida = StringIO()
        call_command("seed_apresentacao", stdout=saida)

        self.assertGreaterEqual(Pedido.objects.filter(status="concluido").count(), 30)
        self.assertEqual(Pedido.objects.filter(status="cancelado").count(), 3)
        self.assertTrue(Entrega.objects.filter(status="pendente").exists())
        self.assertTrue(Produto.objects.filter(estoque__lte=F("estoque_minimo")).exists())
        self.assertTrue(Lote.objects.filter(codigo="VENCIDO-ROSB", quantidade_disponivel__gt=0).exists())
        for produto in Produto.objects.all():
            soma = sum((l.quantidade_disponivel for l in produto.lotes.all()), Decimal("0"))
            self.assertEqual(soma, produto.estoque, produto.nome)

        with self.assertRaises(CommandError):
            call_command("seed_apresentacao", stdout=StringIO())
