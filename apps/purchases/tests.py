from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.catalog.models import Categoria, Produto
from apps.inventory.models import Lote, MovimentacaoEstoque
from apps.purchases.models import Compra, ItemCompra
from apps.purchases.services import cancelar_compra, receber_compra
from apps.suppliers.models import Fornecedor


class ComprasTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser(
            username="admin-compras",
            email="admin-compras@example.com",
            password="StrongPass123!",
        )
        self.atendente = get_user_model().objects.create_user(
            username="atendente-compras",
            password="StrongPass123!",
        )
        self.fornecedor = Fornecedor.objects.create(
            razao_social="Flora Fornecimentos Ltda",
            nome_fantasia="Flora Fornecimentos",
            ativo=True,
        )
        categoria = Categoria.objects.create(nome="Plantas", slug="plantas")
        self.produto = Produto.objects.create(
            nome="Samambaia",
            sku="SAM-01",
            categoria=categoria,
            preco_venda=Decimal("20.00"),
            custo_aquisicao=Decimal("3.50"),
            estoque=Decimal("0"),
        )
        self.outro_produto = Produto.objects.create(
            nome="Jiboia",
            sku="JIB-01",
            categoria=categoria,
            preco_venda=Decimal("25.00"),
            custo_aquisicao=Decimal("3.50"),
            estoque=Decimal("0"),
        )
        self.validade = timezone.localdate() + timedelta(days=15)

    def compra_com_itens(self, itens=None):
        compra = Compra.objects.create(fornecedor=self.fornecedor, usuario=self.admin)
        for item in itens or []:
            ItemCompra.objects.create(
                compra=compra,
                produto=item["produto"],
                quantidade=item.get("quantidade", Decimal("2")),
                custo_unitario=item.get("custo_unitario", Decimal("3.50")),
                codigo_lote=item["codigo_lote"],
                data_validade=item.get("data_validade", self.validade),
            )
        return compra

    def item(self, produto, codigo, quantidade=Decimal("2"), validade=None):
        return {
            "produto": produto,
            "codigo_lote": codigo,
            "quantidade": quantidade,
            "data_validade": validade or self.validade,
        }

    def formset_data(self, linhas):
        data = {
            "fornecedor": self.fornecedor.pk,
            "numero_documento": "NF-001",
            "data_compra": timezone.localdate().isoformat(),
            "observacao": "",
            "itens-TOTAL_FORMS": "6",
            "itens-INITIAL_FORMS": "0",
            "itens-MIN_NUM_FORMS": "1",
            "itens-MAX_NUM_FORMS": "1000",
        }
        campos = ("produto", "quantidade", "custo_unitario", "codigo_lote", "data_validade")
        for indice in range(6):
            linha = linhas[indice] if indice < len(linhas) else {}
            for campo in campos:
                valor = linha.get(campo, "")
                if campo == "data_validade" and valor:
                    valor = valor.isoformat()
                data[f"itens-{indice}-{campo}"] = valor
        return data

    def test_post_cria_compra_pendente_sem_alterar_estoque(self):
        self.client.force_login(self.admin)
        data = self.formset_data([{
            "produto": self.produto.pk,
            "quantidade": "2",
            "custo_unitario": "3.50",
            "codigo_lote": "NF-LOTE-1",
            "data_validade": self.validade,
        }])

        response = self.client.post(reverse("compra_criar"), data)

        compra = Compra.objects.get()
        self.assertRedirects(response, reverse("compra_detalhe", args=[compra.pk]))
        self.assertEqual(compra.status, "pendente")
        self.assertEqual(compra.itens.count(), 1)
        self.produto.refresh_from_db()
        self.assertEqual(self.produto.estoque, Decimal("0"))
        self.assertFalse(Lote.objects.filter(produto=self.produto).exists())

    def test_rejeita_produto_e_codigo_de_lote_duplicados_sem_diferenciar_maiusculas(self):
        self.client.force_login(self.admin)
        data = self.formset_data([
            {
                "produto": self.produto.pk,
                "quantidade": "2",
                "custo_unitario": "3.50",
                "codigo_lote": "LOTE-A",
                "data_validade": self.validade,
            },
            {
                "produto": self.produto.pk,
                "quantidade": "3",
                "custo_unitario": "3.50",
                "codigo_lote": "lote-a",
                "data_validade": self.validade,
            },
        ])

        response = self.client.post(reverse("compra_criar"), data)

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Compra.objects.exists())

    def test_rejeita_item_com_validade_anterior_a_hoje_na_criacao(self):
        self.client.force_login(self.admin)
        data = self.formset_data([{
            "produto": self.produto.pk,
            "quantidade": "2",
            "custo_unitario": "3.50",
            "codigo_lote": "LOTE-VENCIDO",
            "data_validade": timezone.localdate() - timedelta(days=1),
        }])

        response = self.client.post(reverse("compra_criar"), data)

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Compra.objects.exists())

    def test_receber_cria_lotes_movimentacoes_e_atualiza_estoque(self):
        compra = self.compra_com_itens([
            self.item(self.produto, "L-SAM", Decimal("3")),
            self.item(self.outro_produto, "L-JIB", Decimal("4")),
        ])

        recebida = receber_compra(compra, self.admin)

        self.assertEqual(recebida.status, "recebida")
        self.assertEqual(recebida.itens.filter(lote__isnull=False).count(), 2)
        self.produto.refresh_from_db()
        self.outro_produto.refresh_from_db()
        self.assertEqual(self.produto.estoque, Decimal("3"))
        self.assertEqual(self.outro_produto.estoque, Decimal("4"))
        self.assertEqual(Lote.objects.count(), 2)
        self.assertEqual(
            MovimentacaoEstoque.objects.filter(tipo="entrada", usuario=self.admin).count(),
            2,
        )

    def test_receber_compra_duas_vezes_nao_duplica_estoque(self):
        compra = self.compra_com_itens([self.item(self.produto, "L-SAM")])
        receber_compra(compra, self.admin)

        with self.assertRaises(ValidationError):
            receber_compra(compra, self.admin)

        self.produto.refresh_from_db()
        self.assertEqual(self.produto.estoque, Decimal("2"))
        self.assertEqual(Lote.objects.filter(produto=self.produto).count(), 1)

    def test_recebimento_com_erro_no_segundo_item_reverte_toda_a_operacao(self):
        compra = self.compra_com_itens([
            self.item(self.produto, "L-NOVO"),
            self.item(self.outro_produto, "L-EXISTENTE"),
        ])
        Lote.objects.create(
            produto=self.outro_produto,
            codigo="L-EXISTENTE",
            quantidade_inicial=Decimal("1"),
            quantidade_disponivel=Decimal("1"),
            data_entrada=timezone.localdate(),
            data_validade=self.validade,
            custo_unitario=Decimal("3.50"),
        )

        with self.assertRaises(ValidationError):
            receber_compra(compra, self.admin)

        compra.refresh_from_db()
        self.produto.refresh_from_db()
        self.assertEqual(compra.status, "pendente")
        self.assertEqual(self.produto.estoque, Decimal("0"))
        self.assertFalse(Lote.objects.filter(produto=self.produto).exists())

    def test_recebimento_rejeita_validade_anterior_a_hoje(self):
        compra = self.compra_com_itens([
            self.item(self.produto, "L-VENCIDO", validade=timezone.localdate() - timedelta(days=1)),
        ])

        with self.assertRaises(ValidationError):
            receber_compra(compra, self.admin)

    def test_funcionario_consulta_e_recebe_mas_nao_cria_ou_cancela_compras(self):
        compra = self.compra_com_itens([self.item(self.produto, "L-SAM")])
        self.client.force_login(self.atendente)

        response = self.client.post(reverse("compra_receber", args=[compra.pk]))
        self.assertEqual(response.status_code, 302)
        compra.refresh_from_db()
        self.assertEqual(compra.status, "recebida")

        response = self.client.post(reverse("compra_criar"), {})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Compra.objects.count(), 1)
        self.assertEqual(self.client.get(reverse("compra_detalhe", args=[compra.pk])).status_code, 200)

        pendente = self.compra_com_itens([self.item(self.outro_produto, "L-JIB")])
        response = self.client.post(reverse("compra_cancelar", args=[pendente.pk]))
        self.assertEqual(response.status_code, 403)
        pendente.refresh_from_db()
        self.assertEqual(pendente.status, "pendente")

    def test_recebimento_exige_post(self):
        compra = self.compra_com_itens([self.item(self.produto, "L-SAM")])
        self.client.force_login(self.admin)

        response = self.client.get(reverse("compra_receber", args=[compra.pk]))

        self.assertEqual(response.status_code, 405)

    def test_cancelar_compra_so_altera_pendentes(self):
        pendente = self.compra_com_itens([self.item(self.produto, "L-PENDENTE")])
        cancelada = cancelar_compra(pendente, self.admin)
        self.assertEqual(cancelada.status, "cancelada")
        with self.assertRaises(ValidationError):
            receber_compra(cancelada, self.admin)

        recebida = self.compra_com_itens([self.item(self.outro_produto, "L-RECEBIDA")])
        receber_compra(recebida, self.admin)
        with self.assertRaises(ValidationError):
            cancelar_compra(recebida, self.admin)

    def test_lista_filtra_fornecedor_e_status_calcula_total_e_detalhe_mostra_recebimento(self):
        compra = self.compra_com_itens([
            self.item(self.produto, "L-SAM", Decimal("10")),
            self.item(self.outro_produto, "L-JIB", Decimal("10")),
        ])
        self.client.force_login(self.admin)

        response = self.client.get(reverse("compras_lista"), {
            "q": "Fornecimentos",
            "status": "pendente",
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "70,00")
        self.assertContains(response, reverse("compra_detalhe", args=[compra.pk]))
        self.assertContains(
            self.client.get(reverse("compra_detalhe", args=[compra.pk])),
            "Confirmar recebimento",
        )
