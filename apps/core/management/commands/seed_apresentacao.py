"""Popula o FloraERP com dados fictícios para apresentação.

Tudo passa pelos serviços do sistema (entrada de lote, venda, cancelamento,
recebimento de compra, perda), então estoque, lotes, movimentações e
relatórios ficam consistentes entre si. As datas são relativas a hoje.
"""
import random
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from apps.catalog.models import Categoria, FichaBotanica, ItemKit, Kit, Produto
from apps.customers.models import Cliente
from apps.deliveries.models import Entrega
from apps.inventory.models import MovimentacaoEstoque, PerdaEstoque
from apps.inventory.services import baixar_estoque, registrar_entrada
from apps.purchases.models import Compra, ItemCompra
from apps.purchases.services import cancelar_compra, receber_compra
from apps.sales.models import HistoricoStatusPedido, Pagamento, Pedido
from apps.sales.services import cancelar_pedido, concluir_pedido, registrar_status_inicial
from apps.suppliers.models import Fornecedor

# nome, sku, categoria, preço, estoque mínimo, quantidade inicial, validade (dias a partir de hoje)
PRODUTOS = [
    ("Rosa vermelha", "FLR-ROSA-001", "Flores", "18.90", 20, 90, 12),
    ("Rosa branca", "FLR-ROSA-002", "Flores", "18.90", 20, 70, 11),
    ("Girassol", "FLR-GIR-001", "Flores", "12.00", 10, 9, 9),
    ("Tulipa", "FLR-TUL-001", "Flores", "22.00", 15, 60, 10),
    ("Lisiantos", "FLR-LIS-001", "Flores", "28.00", 10, 40, 13),
    ("Gérbera", "FLR-GER-001", "Flores", "9.50", 20, 80, 12),
    ("Buquê misto pronto", "FLR-BUQ-001", "Flores", "89.90", 5, 14, 8),
    ("Orquídea Phalaenopsis", "PLT-ORQ-001", "Plantas", "79.90", 5, 18, 45),
    ("Lírio da paz", "PLT-LIR-001", "Plantas", "42.50", 4, 15, 50),
    ("Suculenta mix", "PLT-SUC-001", "Plantas", "12.90", 15, 60, 90),
    ("Samambaia", "PLT-SAM-001", "Plantas", "34.90", 6, 20, 40),
    ("Violeta", "PLT-VIO-001", "Plantas", "19.90", 8, 7, 35),
    ("Jiboia", "PLT-JIB-001", "Plantas", "29.90", 5, 22, 60),
    ("Espada-de-são-jorge", "PLT-ESP-001", "Plantas", "39.90", 4, 16, 70),
    ("Vaso cerâmico P", "VAS-CER-001", "Vasos e acessórios", "24.90", 6, 30, 700),
    ("Vaso cerâmico M", "VAS-CER-002", "Vasos e acessórios", "39.90", 5, 4, 700),
    ("Cachepô de vime", "VAS-VIM-001", "Vasos e acessórios", "32.00", 5, 18, 700),
    ("Cartão de mensagem", "ACE-CAR-001", "Vasos e acessórios", "4.50", 30, 150, 720),
    ("Fita de cetim", "ACE-FIT-001", "Vasos e acessórios", "6.00", 10, 40, 720),
    ("Terra adubada 2 kg", "INS-TER-001", "Insumos", "14.90", 10, 50, 500),
    ("Adubo NPK 500 g", "INS-NPK-001", "Insumos", "18.90", 8, 30, 500),
    ("Espuma floral", "INS-ESP-001", "Insumos", "7.50", 15, 60, 600),
]

CIENTIFICOS = {
    "Rosa vermelha": ("Rosa × hybrida", "Sol pleno ou luz forte", "Trocar a água do vaso a cada 2 dias."),
    "Orquídea Phalaenopsis": ("Phalaenopsis spp.", "Luz indireta", "Regar quando o substrato estiver seco."),
    "Lírio da paz": ("Spathiphyllum wallisii", "Meia-sombra", "Manter o substrato levemente úmido."),
    "Samambaia": ("Nephrolepis exaltata", "Luz difusa", "Regas frequentes; gosta de umidade."),
    "Jiboia": ("Epipremnum aureum", "Meia-sombra", "Regar quando a terra secar."),
    "Suculenta mix": ("Echeveria spp.", "Sol pleno", "Regar a cada 10 dias."),
    "Espada-de-são-jorge": ("Dracaena trifasciata", "Luz indireta ou sol", "Regar com moderação."),
    "Violeta": ("Saintpaulia ionantha", "Luz indireta", "Regar pela base, sem molhar as folhas."),
}

CLIENTES = [
    ("Marcela Ribeiro", "Rua das Acácias", "120", "Centro", "Capivari"),
    ("Paulo Henrique Lima", "Av. Brasil", "455", "Jardim Europa", "Capivari"),
    ("Fernanda Castro", "Rua Quinze de Novembro", "88", "Centro", "Capivari"),
    ("Joana Martins", "Rua Sete de Setembro", "301", "Vila Nova", "Rafard"),
    ("Ricardo Almeida", "Rua dos Ipês", "47", "Jardim Primavera", "Capivari"),
    ("Camila Duarte", "Av. Independência", "1020", "Centro", "Piracicaba"),
    ("Sérgio Batista", "Rua Tiradentes", "15", "Centro", "Mombuca"),
    ("Luciana Prado", "Rua das Palmeiras", "230", "Jardim Alvorada", "Capivari"),
    ("Antônio Carvalho", "Rua Goiás", "76", "Vila Rica", "Capivari"),
    ("Beatriz Nunes", "Rua Santos Dumont", "512", "Centro", "Rafard"),
    ("Helena Tavares", "Av. Paulista de Cima", "64", "Jardim Planalto", "Capivari"),
    ("Diego Fonseca", "Rua Pernambuco", "199", "Centro", "Capivari"),
]

FORNECEDORES = [
    ("Flores do Vale Ltda", "Flores do Vale", "Atibaia", "Carla Mendes"),
    ("Cooperativa Holambra Flores", "Holambra Flores", "Holambra", "Edson Freitas"),
    ("Viveiro Verde Vida ME", "Verde Vida", "Piracicaba", "Rita Gomes"),
    ("Casa dos Vasos Comércio Ltda", "Casa dos Vasos", "Campinas", "Mário Santos"),
]

PAGAMENTOS = ["pix", "pix", "pix", "credito", "credito", "debito", "dinheiro"]


def _cnpj_valido(base12):
    digitos = [int(c) for c in base12]
    for pesos in ([5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2], [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]):
        soma = sum(d * p for d, p in zip(digitos, pesos))
        resto = soma % 11
        digitos.append(0 if resto < 2 else 11 - resto)
    return "".join(map(str, digitos))


def _momento(dia, hora, minuto):
    return timezone.make_aware(datetime.combine(dia, time(hora, minuto)))


class Command(BaseCommand):
    help = "Popula o sistema com dados fictícios realistas para apresentação."

    def add_arguments(self, parser):
        parser.add_argument("--forcar", action="store_true",
                            help="Executa mesmo que já existam pedidos (pode duplicar dados de vendas).")
        parser.add_argument("--senha-gerente", default="Gerente@1234",
                            help="Senha do usuário gerente criado (só se ele ainda não existir).")
        parser.add_argument("--vendas", type=int, default=48, help="Quantidade de vendas a gerar.")

    @transaction.atomic
    def handle(self, *args, **options):
        if Pedido.objects.exists() and not options["forcar"]:
            raise CommandError(
                "Já existem pedidos neste banco. Use um banco vazio ou execute com --forcar."
            )
        self.rng = random.Random(2026)
        self.hoje = timezone.localdate()

        self._usuarios(options["senha_gerente"])
        self._catalogo()
        self._clientes()
        self._estoque_inicial()
        self._vendas(options["vendas"])
        self._compras()
        self._entregas()
        self._perdas()
        self._conferir()

        self.stdout.write(self.style.SUCCESS("Dados de apresentação criados."))
        self.stdout.write(
            f"  Produtos: {Produto.objects.count()} | Clientes: {Cliente.objects.count()} | "
            f"Pedidos: {Pedido.objects.count()} | Entregas: {Entrega.objects.count()} | "
            f"Compras: {Compra.objects.count()}"
        )
        self.stdout.write("  Logins de demonstração:")
        self.stdout.write(f"    gerente  / {options['senha_gerente']}  (perfil Gerente)")
        self.stdout.write("    roberto  / Roberto@1234 (Funcionário, se criado agora)")
        self.stdout.write("    ana      / Ana@12345    (Funcionário, se criada agora)")

    # ---------- usuários ----------
    def _usuarios(self, senha_gerente):
        User = get_user_model()
        grupo_gerente, _ = Group.objects.get_or_create(name="Gerente")
        grupo_func, _ = Group.objects.get_or_create(name="Funcionário")
        definicoes = [
            ("gerente", "Marina", "Souza", senha_gerente, grupo_gerente),
            ("roberto", "Roberto", "Alves", "Roberto@1234", grupo_func),
            ("ana", "Ana", "Lima", "Ana@12345", grupo_func),
        ]
        self.users = {}
        for username, nome, sobrenome, senha, grupo in definicoes:
            user, criado = User.objects.get_or_create(
                username=username,
                defaults={"first_name": nome, "last_name": sobrenome, "email": f"{username}@example.com"},
            )
            if criado:
                user.set_password(senha)
                user.save()
            user.groups.add(grupo)
            self.users[username] = user

    # ---------- catálogo ----------
    def _catalogo(self):
        categorias = {}
        for nome in ["Flores", "Plantas", "Vasos e acessórios", "Insumos"]:
            categorias[nome], _ = Categoria.objects.get_or_create(
                slug=slugify(nome), defaults={"nome": nome, "descricao": f"Categoria {nome.lower()}"}
            )
        self.produtos = {}
        for nome, sku, cat, preco, minimo, _qtd, _val in PRODUTOS:
            produto, _ = Produto.objects.update_or_create(
                sku=sku,
                defaults={
                    "nome": nome, "categoria": categorias[cat], "preco_venda": Decimal(preco),
                    "custo_aquisicao": (Decimal(preco) * Decimal("0.45")).quantize(Decimal("0.01")),
                    "estoque_minimo": Decimal(minimo), "ativo": True,
                },
            )
            self.produtos[sku] = produto
            if nome in CIENTIFICOS:
                cientifico, luz, rega = CIENTIFICOS[nome]
                FichaBotanica.objects.update_or_create(produto=produto, defaults={
                    "nome_cientifico": cientifico, "iluminacao": luz, "rega": rega,
                    "cuidados_especiais": "Evitar correntes de ar e sol direto no meio do dia.",
                })
        self.kits = []
        for nome, preco, itens in [
            ("Presente Botânico", "99.90", [("PLT-ORQ-001", 1), ("VAS-CER-001", 1)]),
            ("Kit Cuidados com Plantas", "44.90", [("INS-TER-001", 1), ("INS-NPK-001", 1)]),
        ]:
            kit, _ = Kit.objects.get_or_create(nome=nome, defaults={"preco_venda": Decimal(preco), "ativo": True})
            for sku, qtd in itens:
                ItemKit.objects.get_or_create(kit=kit, produto=self.produtos[sku], defaults={"quantidade": Decimal(qtd)})
            self.kits.append(kit)

    def _clientes(self):
        self.clientes = []
        for indice, (nome, rua, numero, bairro, cidade) in enumerate(CLIENTES):
            telefone = f"(19) 99{indice:03d}-{1000 + indice * 7:04d}"
            cliente, _ = Cliente.objects.get_or_create(nome=nome, defaults={
                "telefone": telefone, "whatsapp": telefone,
                "email": f"{slugify(nome).replace('-', '.')}@example.com",
                "endereco": rua, "numero": numero, "bairro": bairro, "cidade": cidade, "estado": "SP",
                "observacoes": "Cadastro fictício para apresentação.",
            })
            self.clientes.append(cliente)

    # ---------- estoque ----------
    def _estoque_inicial(self):
        gerente = self.users["gerente"]
        entrada = self.hoje - timedelta(days=30)
        for nome, sku, _cat, _preco, _min, qtd, validade in PRODUTOS:
            produto = self.produtos[sku]
            registrar_entrada(
                produto, f"L{entrada:%y%m%d}-{sku[-3:]}", Decimal(qtd), entrada,
                self.hoje + timedelta(days=validade), produto.custo_aquisicao, gerente,
                "Estoque inicial da apresentação.",
            )

    # ---------- vendas ----------
    def _vendas(self, quantidade):
        usuarios = list(self.users.values())
        # Produtos que devem terminar com estoque baixo ficam fora do sorteio.
        reservados = {"FLR-GIR-001", "PLT-VIO-001", "VAS-CER-002", "FLR-BUQ-001"}
        elegiveis = [p for sku, p in self.produtos.items() if sku not in reservados]
        gerados = tentativas = 0
        self.pedidos = []
        while gerados < quantidade and tentativas < quantidade * 4:
            tentativas += 1
            dias_atras = min(int(self.rng.expovariate(1 / 11)), 29)
            dia = self.hoje - timedelta(days=dias_atras)
            if dia.weekday() == 6 and self.rng.random() < 0.7:
                continue
            momento = _momento(dia, self.rng.randint(9, 18), self.rng.choice([0, 10, 25, 40, 55]))
            atendente = self.rng.choice(usuarios)
            cliente = self.rng.choice(self.clientes) if self.rng.random() < 0.6 else None
            linhas = self._linhas(elegiveis)
            try:
                with transaction.atomic():
                    pedido = self._concluir(atendente, cliente, linhas)
                    self._datar_pedido(pedido, momento)
            except ValidationError:
                continue
            self.pedidos.append(pedido)
            gerados += 1

        gerente = self.users["gerente"]
        motivos = ["Cliente desistiu da compra", "Produto trocado por outro item", "Erro de lançamento no PDV"]
        for pedido in self.rng.sample(self.pedidos, k=min(3, len(self.pedidos))):
            cancelar_pedido(pedido, gerente, self.rng.choice(motivos))
            quando = pedido.concluido_em + timedelta(hours=1)
            Pedido.objects.filter(pk=pedido.pk).update(cancelado_em=quando)
            HistoricoStatusPedido.objects.filter(pedido=pedido, status_novo="cancelado").update(criado_em=quando)

    def _linhas(self, elegiveis):
        linhas = []
        for produto in self.rng.sample(elegiveis, k=self.rng.choice([1, 1, 2, 2, 3, 4])):
            maximo = 6 if produto.categoria.nome == "Flores" else 2
            linhas.append({"produto_id": produto.pk, "quantidade": self.rng.randint(1, maximo)})
        if self.rng.random() < 0.12:
            linhas.append({"kit_id": self.rng.choice(self.kits).pk, "quantidade": 1})
        return linhas

    def _concluir(self, atendente, cliente, linhas):
        total = Decimal("0")
        for linha in linhas:
            if "kit_id" in linha:
                total += Kit.objects.get(pk=linha["kit_id"]).preco_venda * linha["quantidade"]
            else:
                total += Produto.objects.get(pk=linha["produto_id"]).preco_venda * linha["quantidade"]
        desconto = Decimal("0")
        if total >= 80 and self.rng.random() < 0.2:
            desconto = (total * Decimal("0.05")).quantize(Decimal("0.01"))
        liquido = total - desconto
        pedido = Pedido.objects.create(atendente=atendente, cliente=cliente)
        registrar_status_inicial(pedido, atendente)
        if liquido >= 60 and self.rng.random() < 0.15:
            primeiro = (liquido / 2).quantize(Decimal("0.01"))
            pagamentos = [
                {"forma": "dinheiro", "valor": primeiro},
                {"forma": "pix", "valor": liquido - primeiro},
            ]
            return concluir_pedido(pedido, linhas, "misto", desconto, atendente, pagamentos=pagamentos)
        return concluir_pedido(pedido, linhas, self.rng.choice(PAGAMENTOS), desconto, atendente)

    def _datar_pedido(self, pedido, momento):
        Pedido.objects.filter(pk=pedido.pk).update(criado_em=momento, concluido_em=momento)
        Pagamento.objects.filter(pedido=pedido).update(criado_em=momento)
        HistoricoStatusPedido.objects.filter(pedido=pedido).update(criado_em=momento)
        MovimentacaoEstoque.objects.filter(referencia=str(pedido.numero)).update(criado_em=momento)
        pedido.concluido_em = momento

    # ---------- compras e lotes novos ----------
    def _compras(self):
        gerente = self.users["gerente"]
        self.fornecedores = []
        for indice, (razao, fantasia, cidade, contato) in enumerate(FORNECEDORES):
            cnpj = _cnpj_valido(f"1234567{indice}0001")
            fornecedor, _ = Fornecedor.objects.get_or_create(cnpj=cnpj, defaults={
                "razao_social": razao, "nome_fantasia": fantasia, "contato": contato,
                "telefone": f"(19) 3200-{4000 + indice * 11}", "email": f"contato@{slugify(fantasia)}.example.com",
                "cidade": cidade, "estado": "SP", "ativo": True,
            })
            self.fornecedores.append(fornecedor)

        def compra(fornecedor, documento, dias_atras, itens, receber=True):
            registro = Compra.objects.create(
                fornecedor=fornecedor, numero_documento=documento,
                data_compra=self.hoje - timedelta(days=dias_atras), usuario=gerente,
                observacao="Reposição semanal.",
            )
            for sku, qtd, validade, lote in itens:
                produto = self.produtos[sku]
                ItemCompra.objects.create(
                    compra=registro, produto=produto, quantidade=Decimal(qtd),
                    custo_unitario=produto.custo_aquisicao, codigo_lote=lote,
                    data_validade=self.hoje + timedelta(days=validade),
                )
            if receber:
                receber_compra(registro, gerente)
            return registro

        compra(self.fornecedores[0], "NF-10231", 2, [
            ("FLR-ROSA-001", 40, 10, "C231-ROSA"), ("FLR-TUL-001", 25, 8, "C231-TUL"), ("FLR-GER-001", 30, 3, "C231-GER"),
        ])
        compra(self.fornecedores[2], "NF-8841", 1, [
            ("PLT-SUC-001", 30, 80, "C841-SUC"), ("PLT-JIB-001", 10, 4, "C841-JIB"),
        ])
        compra(self.fornecedores[1], "NF-55120", 0, [
            ("FLR-LIS-001", 20, 14, "C512-LIS"), ("FLR-ROSA-002", 20, 9, "C512-ROSB"),
        ])
        compra(self.fornecedores[3], "NF-3302", 0, [
            ("VAS-CER-002", 12, 700, "C330-VCM"), ("VAS-VIM-001", 10, 700, "C330-VIM"),
        ], receber=False)
        cancelada = compra(self.fornecedores[3], "NF-3290", 5, [("VAS-CER-001", 8, 700, "C329-VCP")], receber=False)
        cancelar_compra(cancelada, gerente)

        # Um lote vencido com saldo, para o alerta de validade ficar visível.
        produto = self.produtos["FLR-ROSA-002"]
        registrar_entrada(
            produto, "VENCIDO-ROSB", Decimal("6"), self.hoje - timedelta(days=18),
            self.hoje - timedelta(days=3), produto.custo_aquisicao, gerente,
            "Lote com validade expirada (demonstração de alerta).",
        )

    # ---------- entregas ----------
    def _entregas(self):
        gerente = self.users["gerente"]
        concluidos = [
            p for p in Pedido.objects.filter(status="concluido", cliente__isnull=False, entrega__isnull=True)
            .select_related("cliente").order_by("concluido_em")
        ]
        antigos = concluidos[: max(len(concluidos) - 3, 0)][-8:]
        for pedido in antigos:
            dia = timezone.localtime(pedido.concluido_em).date() + timedelta(days=1)
            self._criar_entrega(pedido, dia, time(10, 30), "entregue", "Paulo (motoboy)",
                                entregue_em=_momento(dia, 11, 20))

        # Pedidos novos de hoje com entrega futura (alimentam o painel).
        for status, dias, hora in [("pendente", 0, time(16, 0)), ("pendente", 1, time(9, 30)), ("em_rota", 0, time(14, 0))]:
            cliente = self.rng.choice(self.clientes)
            linhas = [
                {"produto_id": self.produtos["FLR-BUQ-001"].pk, "quantidade": 1},
                {"produto_id": self.produtos["ACE-CAR-001"].pk, "quantidade": 1},
            ]
            pedido = self._concluir(gerente, cliente, linhas)
            self._criar_entrega(pedido, self.hoje + timedelta(days=dias), hora, status, "Paulo (motoboy)")

    def _criar_entrega(self, pedido, dia, hora, status, responsavel, entregue_em=None):
        c = pedido.cliente
        Entrega.objects.create(
            pedido=pedido, cliente=c, telefone=c.telefone, endereco=c.endereco, numero=c.numero,
            bairro=c.bairro, cidade=c.cidade, estado=c.estado, data_entrega=dia, horario_entrega=hora,
            responsavel=responsavel, status=status, entregue_em=entregue_em,
            observacoes="Entrega fictícia para apresentação.",
        )

    # ---------- perdas ----------
    def _perdas(self):
        usuario = self.users["roberto"]
        casos = [
            ("FLR-TUL-001", 3, "murcho", 6), ("FLR-GER-001", 5, "murcho", 4),
            ("VAS-CER-001", 1, "quebrado", 9), ("PLT-SAM-001", 1, "danificado", 3),
        ]
        for sku, qtd, motivo, dias_atras in casos:
            produto = self.produtos[sku]
            referencia = f"PERDA-SEED-{sku}"
            alocacoes = baixar_estoque(
                produto, Decimal(qtd), tipo="perda", usuario=usuario, referencia=referencia,
                observacao=f"{motivo.capitalize()}: registro de apresentação.",
            )
            movimento = MovimentacaoEstoque.objects.filter(referencia=referencia).order_by("-pk").first()
            perda = PerdaEstoque.objects.create(
                produto=produto, quantidade=Decimal(qtd), motivo=motivo, usuario=usuario,
                observacao="Registro fictício para apresentação.",
                custo_estimado=sum((l.custo_unitario * q for l, q in alocacoes), Decimal("0")),
                movimentacao=movimento,
            )
            quando = _momento(self.hoje - timedelta(days=dias_atras), 17, 10)
            PerdaEstoque.objects.filter(pk=perda.pk).update(criado_em=quando)
            MovimentacaoEstoque.objects.filter(referencia=referencia).update(criado_em=quando)

    # ---------- conferência ----------
    def _conferir(self):
        for produto in Produto.objects.all():
            produto.refresh_from_db()
            soma = sum((l.quantidade_disponivel for l in produto.lotes.all()), Decimal("0"))
            if soma != produto.estoque:
                raise CommandError(f"Estoque inconsistente em {produto.nome}: {produto.estoque} x lotes {soma}.")
