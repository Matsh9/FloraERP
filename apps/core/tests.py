from decimal import Decimal
from datetime import datetime,time
from django.test import TestCase,Client as TestClient
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.db import connection
from django.urls import reverse
from django.test.utils import CaptureQueriesContext
from apps.catalog.forms import ProdutoForm
from apps.catalog.models import Categoria,Produto,Kit,ItemKit
from apps.customers.models import Cliente
from apps.inventory.forms import PerdaForm
from apps.sales.models import ItemPedido,Pedido,Pagamento
from apps.sales.services import concluir_pedido,cancelar_pedido
from apps.inventory.models import PerdaEstoque,MovimentacaoEstoque,Lote
from apps.deliveries.models import Entrega
from apps.purchases.models import Compra
from apps.suppliers.models import Fornecedor
from django.utils import timezone
from datetime import timedelta
class FloraTests(TestCase):
 def setUp(self):
  self.user=get_user_model().objects.create_user(username="admin",password="StrongPass123!",is_superuser=True,is_staff=True)
  self.cat=Categoria.objects.create(nome="Plantas",slug="plantas")
  self.p=Produto.objects.create(nome="Samambaia",sku="SAM-1",categoria=self.cat,preco_venda=Decimal("20.00"),custo_aquisicao=Decimal("8.00"),estoque=Decimal("10"),estoque_minimo=Decimal("2"))
  Lote.objects.create(produto=self.p,codigo="LOTE-TESTE",quantidade_inicial=Decimal("10"),quantidade_disponivel=Decimal("10"),data_entrada=timezone.localdate(),data_validade=None,custo_unitario=Decimal("8"),legado=True)
  self.c=Cliente.objects.create(nome="Cliente Teste",telefone="11999999999")
  self.client=TestClient(); self.client.force_login(self.user)
 def test_dashboard_requires_login_and_loads(self):
  c=TestClient(); self.assertRedirects(c.get(reverse("dashboard")),reverse("login")+"?next=/")
  self.assertEqual(self.client.get(reverse("dashboard")).status_code,200)
 def test_product_list(self): self.assertContains(self.client.get(reverse("catalogo_lista")),"Samambaia")
 def test_global_search_finds_lote_by_code(self):
  response=self.client.get(reverse("pesquisa_global"),{"q":"LOTE-TESTE"})
  self.assertContains(response,"LOTE-TESTE")
  self.assertContains(response,reverse("estoque_lotes"))
 def test_global_search_has_encoded_web_search_link(self):
  response=self.client.get(reverse("pesquisa_global"),{"q":"rosa & margarida"})
  self.assertContains(response,"Pesquisar na web")
  self.assertContains(response,'href="https://www.google.com/search?q=rosa%20%26%20margarida"')
  self.assertContains(response,'target="_blank" rel="noopener"')
 def test_header_shows_combined_inventory_alert_count(self):
  self.p.estoque=Decimal("2")
  self.p.save(update_fields=["estoque"])
  Lote.objects.filter(produto=self.p).update(data_validade=timezone.localdate()+timedelta(days=30))
  self.assertContains(self.client.get(reverse("dashboard")),"Alertas de estoque: 2")
 def test_login_page_does_not_show_inventory_alert_count(self):
  response=TestClient().get(reverse("login"))
  self.assertNotContains(response,"Alertas de estoque:")
 def test_sale_deducts_stock_and_records_price(self):
  order=Pedido.objects.create(atendente=self.user,cliente=self.c)
  concluir_pedido(order,[{"produto_id":self.p.pk,"quantidade":"2"}],"pix",Decimal("5"),self.user)
  self.p.refresh_from_db(); order.refresh_from_db()
  self.assertEqual(self.p.estoque,Decimal("8")); self.assertEqual(order.total,Decimal("35.00"))
  self.assertEqual(order.itens.first().preco_unitario,Decimal("20.00"))
 def test_sale_blocks_negative_stock(self):
  order=Pedido.objects.create(atendente=self.user)
  with self.assertRaises(ValidationError): concluir_pedido(order,[{"produto_id":self.p.pk,"quantidade":"20"}],"pix",Decimal("0"),self.user)
  self.p.refresh_from_db(); self.assertEqual(self.p.estoque,Decimal("10"))
 def test_kit_deducts_components(self):
  kit=Kit.objects.create(nome="Kit",preco_venda=Decimal("30"))
  ItemKit.objects.create(kit=kit,produto=self.p,quantidade=Decimal("2"))
  order=Pedido.objects.create(atendente=self.user)
  concluir_pedido(order,[{"kit_id":kit.pk,"quantidade":"2"}],"pix",Decimal("0"),self.user)
  self.p.refresh_from_db(); self.assertEqual(self.p.estoque,Decimal("6"))
 def test_cancel_restores_stock_without_deleting_history(self):
  order=Pedido.objects.create(atendente=self.user)
  concluir_pedido(order,[{"produto_id":self.p.pk,"quantidade":"1"}],"pix",Decimal("0"),self.user)
  cancelar_pedido(order,self.user,"Teste de estorno")
  self.p.refresh_from_db(); order.refresh_from_db()
  self.assertEqual(self.p.estoque,Decimal("10")); self.assertEqual(order.status,"cancelado")
  self.assertTrue(MovimentacaoEstoque.objects.filter(tipo="estorno").exists())
 def test_low_stock_alert(self):
  self.p.estoque=Decimal("2"); self.p.save(); Lote.objects.filter(produto=self.p).update(quantidade_inicial=Decimal("2"),quantidade_disponivel=Decimal("2"))
  self.assertEqual(self.client.get(reverse("estoque_alertas")).status_code,200)
 def test_expiry_alert_is_shown_and_updates_from_current_date(self):
  lote=Lote.objects.get(produto=self.p)
  lote.data_validade=timezone.localdate()+timedelta(days=30); lote.legado=False
  lote.save(update_fields=["data_validade","legado"])
  self.assertContains(self.client.get(reverse("estoque_alertas")),"Próximo do vencimento")
  lote.data_validade=timezone.localdate()+timedelta(days=31); lote.save(update_fields=["data_validade"])
  self.assertNotContains(self.client.get(reverse("estoque_alertas")),"Próximo do vencimento")

 def test_producto_form_restricts_integer_stock_and_labels_currency_and_sku(self):
  form = ProdutoForm(data={
   "nome": "Rosa",
   "sku": "ROS-001",
   "categoria": self.cat.pk,
   "descricao": "Teste",
   "preco_venda": "29.90",
   "custo_aquisicao": "12.50",
   "estoque": "3.5",
   "estoque_minimo": "1",
   "unidade": "un",
   "ativo": True,
  })
  self.assertTrue(form.is_valid(), form.errors)
  self.assertEqual(form.cleaned_data["estoque"], Decimal("0"))
  self.assertIn("Estoque", form.fields["estoque"].label)
  self.assertIn("R$", form.fields["preco_venda"].label)
  self.assertIn("SKU", form.fields["sku"].label)
  self.assertIn("\"", form.fields["sku"].label)
  self.assertIn("Código", form.fields["sku"].label)

 def test_loss_form_calculates_cost_from_product_times_quantity(self):
  self.p.preco_venda = Decimal("42.50")
  self.p.save(update_fields=["preco_venda"])
  form = PerdaForm(data={
   "produto": self.p.pk,
   "quantidade": "2",
   "motivo": "murcho",
   "observacao": "Teste",
   "custo_estimado": "",
  })
  self.assertTrue(form.is_valid(), form.errors)
  self.assertEqual(form.cleaned_data["custo_estimado"], Decimal("85.00"))

 def test_cpf_validation(self):
  c=Cliente(nome="CPF",telefone="11999",cpf="111.111.111-11")
  with self.assertRaises(ValidationError): c.full_clean()

 def test_dashboard_indicators_cover_today_month_inventory_deliveries_and_statuses(self):
  hoje=timezone.localdate()
  inicio_mes=hoje.replace(day=1)
  dia_anterior_mes=inicio_mes-timedelta(days=1)
  venda_hoje=Pedido.objects.create(status="concluido",total=Decimal("100"),concluido_em=timezone.make_aware(datetime.combine(hoje,time(12))))
  venda_mes_anterior=Pedido.objects.create(status="concluido",total=Decimal("200"),concluido_em=timezone.make_aware(datetime.combine(dia_anterior_mes,time(12))))
  cancelado=Pedido.objects.create(status="cancelado",total=Decimal("500"),concluido_em=timezone.make_aware(datetime.combine(hoje,time(13))))
  Pedido.objects.create(status="aberto")
  for pedido,nome,quantidade,total in (
   (venda_hoje,"Samambaia",Decimal("2"),Decimal("100")),
   (venda_mes_anterior,"Rosa antiga",Decimal("8"),Decimal("200")),
   (cancelado,"Venda cancelada",Decimal("10"),Decimal("500")),
  ):
   ItemPedido.objects.create(pedido=pedido,produto=self.p,nome_item=nome,quantidade=quantidade,preco_unitario=total/quantidade,total=total)
  self.p.estoque=Decimal("2")
  self.p.save(update_fields=["estoque"])
  lote=Lote.objects.get(produto=self.p)
  lote.data_validade=hoje+timedelta(days=30)
  lote.save(update_fields=["data_validade"])
  Entrega.objects.create(pedido=venda_hoje,cliente=self.c,telefone="5511999999999",endereco="Rua A",data_entrega=hoje,horario_entrega=time(12),status="pendente")
  Entrega.objects.create(pedido=venda_mes_anterior,cliente=self.c,telefone="5511999999999",endereco="Rua B",data_entrega=hoje,horario_entrega=time(12),status="em_rota")

  response=self.client.get(reverse("dashboard"))
  self.assertEqual(response.context["vendas_hoje"],Decimal("100"))
  self.assertEqual(response.context["pedidos_hoje"],1)
  self.assertEqual(response.context["vendas_mes"],Decimal("100"))
  self.assertEqual(response.context["ticket_medio_mes"],Decimal("100"))
  self.assertEqual(response.context["produtos_abaixo_minimo"],1)
  self.assertEqual(response.context["lotes_alerta"],1)
  self.assertEqual(response.context["entregas_pendentes"],1)
  self.assertEqual(response.context["entregas_em_rota"],1)
  status={item["status"]:item["total"] for item in response.context["pedidos_por_status"]}
  self.assertEqual(status,{"aberto":1,"concluido":2,"cancelado":1})
  self.assertEqual(response.context["top_produtos"][0]["nome_item"],"Samambaia")

 def test_dashboard_is_restricted_to_managers(self):
  comum=get_user_model().objects.create_user(username="comum",password="senha123")
  self.client.force_login(comum)
  response=self.client.get(reverse("dashboard"))
  self.assertRedirects(response,reverse("inicio"))

  grupo=Group.objects.create(name="Administrador")
  comum.groups.add(grupo)
  response=self.client.get(reverse("dashboard"))
  self.assertTrue(response.context["is_admin"])
  self.assertContains(response,"Vendas de hoje")

 def test_dashboard_uses_at_most_twelve_queries(self):
  with CaptureQueriesContext(connection) as queries:
   response=self.client.get(reverse("dashboard"))
  self.assertEqual(response.status_code,200)
  self.assertLessEqual(len(queries),12, f"Dashboard used {len(queries)} queries.")


class PesquisaGlobalTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.admin = user_model.objects.create_superuser(
            username="admin-pesquisa",
            email="admin-pesquisa@example.com",
            password="StrongPass123!",
        )
        self.admin.first_name = "Ana"
        self.admin.last_name = "Pesquisa"
        self.admin.save(update_fields=["first_name", "last_name"])
        self.comum = user_model.objects.create_user(
            username="comum-pesquisa",
            password="StrongPass123!",
        )
        self.cliente = Cliente.objects.create(
            nome="Cliente Busca Global",
            telefone="11999999999",
        )
        self.pedido = Pedido.objects.create(
            atendente=self.admin,
            cliente=self.cliente,
            status="concluido",
            total=Decimal("100.00"),
        )
        self.pagamento = Pagamento.objects.create(
            pedido=self.pedido,
            forma="pix",
            valor=Decimal("50.00"),
            referencia="REF-BUSCA-123",
        )
        self.fornecedor = Fornecedor.objects.create(
            razao_social="Fornecedor Busca Global Ltda",
        )
        self.compra = Compra.objects.create(
            fornecedor=self.fornecedor,
            numero_documento="NF-BUSCA-456",
        )

    def test_pesquisa_por_nome_de_cliente_encontra_venda(self):
        self.client.force_login(self.admin)

        response = self.client.get(reverse("pesquisa_global"), {"q": "Cliente Busca"})

        self.assertEqual(response.status_code, 200)
        self.assertIn(self.pedido, response.context["pedidos"])
        self.assertIn(self.pagamento, response.context["pagamentos"])
        self.assertContains(response, reverse("venda_detalhe", args=[self.pedido.pk]))
        self.assertContains(response, self.pedido.numero.hex[:8])
        self.assertContains(response, "Concluído")

    def test_pesquisa_por_atendente_encontra_venda(self):
        self.client.force_login(self.comum)

        for termo in ("admin-pesquisa", "Ana", "Pesquisa"):
            with self.subTest(termo=termo):
                response = self.client.get(reverse("pesquisa_global"), {"q": termo})
                self.assertNotIn(self.pedido, response.context["pedidos"])

        pedido_proprio = Pedido.objects.create(
            atendente=self.comum,
            cliente=self.cliente,
            status="concluido",
            total=Decimal("25.00"),
        )
        response = self.client.get(
            reverse("pesquisa_global"),
            {"q": self.comum.username},
        )
        self.assertIn(pedido_proprio, response.context["pedidos"])
        self.assertNotIn(self.pedido, response.context["pedidos"])

        response = self.client.get(
            reverse("pesquisa_global"),
            {"q": "Fornecedor Busca Global"},
        )
        self.assertFalse(response.context["fornecedores"])

    def test_pesquisa_por_referencia_encontra_pagamento(self):
        self.client.force_login(self.comum)

        response = self.client.get(reverse("pesquisa_global"), {"q": "REF-BUSCA-123"})

        self.assertNotIn(self.pagamento, response.context["pagamentos"])
        self.assertNotContains(response, reverse("venda_comprovante", args=[self.pedido.pk]))

    def test_pesquisa_por_valor_com_ponto_ou_virgula_encontra_pagamento(self):
        self.client.force_login(self.admin)

        for termo in ("50,00", "50.00"):
            with self.subTest(termo=termo):
                response = self.client.get(reverse("pesquisa_global"), {"q": termo})
                self.assertEqual(
                    [pagamento.pk for pagamento in response.context["pagamentos"]],
                    [self.pagamento.pk],
                )

    def test_pesquisa_por_rotulo_da_forma_encontra_pagamento(self):
        self.pagamento.forma = "credito"
        self.pagamento.save(update_fields=["forma"])
        self.client.force_login(self.admin)

        response = self.client.get(reverse("pesquisa_global"), {"q": "crédito"})

        self.assertIn(self.pagamento, response.context["pagamentos"])

    def test_pesquisa_por_documento_encontra_compra_para_administrador(self):
        self.client.force_login(self.admin)

        response = self.client.get(reverse("pesquisa_global"), {"q": "NF-BUSCA-456"})

        self.assertIn(self.compra, response.context["compras"])
        self.assertContains(response, reverse("compra_detalhe", args=[self.compra.pk]))

    def test_compra_permanece_visivel_para_usuario_comum_como_na_lista_e_detalhe(self):
        self.client.force_login(self.comum)

        response = self.client.get(reverse("pesquisa_global"), {"q": "NF-BUSCA-456"})

        self.assertIn(self.compra, response.context["compras"])

    def test_pesquisa_por_razao_social_encontra_compra(self):
        self.client.force_login(self.admin)

        response = self.client.get(
            reverse("pesquisa_global"),
            {"q": "Fornecedor Busca Global"},
        )

        self.assertIn(self.compra, response.context["compras"])

    def test_pagamento_estornado_aparece_marcado(self):
        self.pagamento.estornado_em = timezone.now()
        self.pagamento.save(update_fields=["estornado_em"])
        self.client.force_login(self.admin)

        response = self.client.get(reverse("pesquisa_global"), {"q": "REF-BUSCA-123"})

        self.assertContains(response, "Estornado")

    def test_termo_vazio_nao_consulta_bancos_de_dados(self):
        from apps.core.search import buscar_global

        with CaptureQueriesContext(connection) as queries:
            resultados = buscar_global("")
            for queryset in resultados.values():
                self.assertEqual(list(queryset), [])

        self.assertEqual(len(queries), 0)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("pesquisa_global")).status_code, 200)

    def test_termo_com_mais_de_cem_caracteres_e_limitado(self):
        self.client.force_login(self.admin)

        response = self.client.get(reverse("pesquisa_global"), {"q": "x" * 101})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["q"]), 100)

    def test_termo_numerico_decimal_fora_da_precisao_nao_gera_erro(self):
        self.client.force_login(self.admin)

        response = self.client.get(reverse("pesquisa_global"), {"q": "9" * 100})

        self.assertEqual(response.status_code, 200)

    def test_usuario_anonimo_e_redirecionado_para_login(self):
        response = self.client.get(reverse("pesquisa_global"), {"q": "teste"})

        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('pesquisa_global')}%3Fq%3Dteste",
        )
