from django.db import models
from django.core.exceptions import ValidationError
class Categoria(models.Model):
    nome=models.CharField(max_length=100,unique=True)
    slug=models.SlugField(unique=True)
    descricao=models.TextField(blank=True)
    ativa=models.BooleanField(default=True)
    def __str__(self): return self.nome

    def clean(self):
        super().clean()
        self.nome = (self.nome or "").strip()
        self.slug = (self.slug or "").strip().lower()
        if not self.nome:
            raise ValidationError({"nome": "Informe o nome da categoria."})

class Produto(models.Model):
    UNIDADES=[("un","Unidade"),("vaso","Vaso"),("muda","Muda"),("pct","Pacote"),("kg","Kg"),("m","Metro")]
    nome=models.CharField(max_length=160)
    sku=models.CharField(max_length=40,unique=True)
    categoria=models.ForeignKey(Categoria,on_delete=models.PROTECT,related_name="produtos")
    descricao=models.TextField(blank=True)
    imagem=models.ImageField(upload_to="produtos/",blank=True,null=True)
    preco_venda=models.DecimalField(max_digits=10,decimal_places=2)
    custo_aquisicao=models.DecimalField(max_digits=10,decimal_places=2,default=0)
    estoque=models.DecimalField(max_digits=10,decimal_places=2,default=0)
    estoque_minimo=models.DecimalField(max_digits=10,decimal_places=2,default=0)
    data_validade=models.DateField(null=True,blank=True)
    unidade=models.CharField(max_length=10,choices=UNIDADES,default="un")
    ativo=models.BooleanField(default=True)
    criado_em=models.DateTimeField(auto_now_add=True)
    atualizado_em=models.DateTimeField(auto_now=True)
    class Meta:
        ordering=["nome"]
        constraints=[
            models.CheckConstraint(condition=models.Q(estoque__gte=0), name="produto_estoque_nao_negativo"),
            models.CheckConstraint(condition=models.Q(estoque_minimo__gte=0), name="produto_estoque_minimo_nao_negativo"),
        ]
    def __str__(self): return f"{self.nome} ({self.sku})"

    def clean(self):
        super().clean()
        self.nome = (self.nome or "").strip()
        self.sku = (self.sku or "").strip().upper()
        erros = {}
        if not self.nome:
            erros["nome"] = "Informe o nome do produto."
        if not self.sku:
            erros["sku"] = "Informe o SKU do produto."
        if self.preco_venda is not None and self.preco_venda < 0:
            erros["preco_venda"] = "O preço de venda não pode ser negativo."
        if self.custo_aquisicao is not None and self.custo_aquisicao < 0:
            erros["custo_aquisicao"] = "O custo de aquisição não pode ser negativo."
        if self.estoque is not None and self.estoque < 0:
            erros["estoque"] = "O estoque não pode ser negativo."
        if self.estoque_minimo is not None and self.estoque_minimo < 0:
            erros["estoque_minimo"] = "O estoque mínimo não pode ser negativo."
        if erros:
            raise ValidationError(erros)

    @property
    def estoque_baixo(self): return self.estoque <= self.estoque_minimo
class FichaBotanica(models.Model):
    produto=models.OneToOneField(Produto,on_delete=models.CASCADE,related_name="ficha_botanica")
    nome_cientifico=models.CharField(max_length=180,blank=True)
    iluminacao=models.CharField(max_length=180,blank=True)
    rega=models.TextField(blank=True)
    temperatura=models.CharField(max_length=180,blank=True)
    cuidados_especiais=models.TextField(blank=True)
    beneficios_usos=models.TextField(blank=True,help_text="Informação educativa; não substitui orientação profissional.")
    argumentos_venda=models.TextField(blank=True)
    complementares=models.ManyToManyField(Produto,blank=True,related_name="recomendado_com")
    def __str__(self): return f"Ficha: {self.produto.nome}"
class Kit(models.Model):
    nome=models.CharField(max_length=140)
    descricao=models.TextField(blank=True)
    imagem=models.ImageField(upload_to="kits/",blank=True,null=True)
    preco_venda=models.DecimalField(max_digits=10,decimal_places=2)
    ativo=models.BooleanField(default=True)
    criado_em=models.DateTimeField(auto_now_add=True)
    def __str__(self): return self.nome

    def clean(self):
        super().clean()
        self.nome = (self.nome or "").strip()
        if not self.nome:
            raise ValidationError({"nome": "Informe o nome do kit."})
        if self.preco_venda is not None and self.preco_venda < 0:
            raise ValidationError({"preco_venda": "O preço do kit não pode ser negativo."})

class ItemKit(models.Model):
    kit=models.ForeignKey(Kit,on_delete=models.CASCADE,related_name="componentes")
    produto=models.ForeignKey(Produto,on_delete=models.PROTECT)
    quantidade=models.DecimalField(max_digits=8,decimal_places=2)
    class Meta: constraints=[models.UniqueConstraint(fields=["kit","produto"],name="kit_produto_unico")]

    def clean(self):
        super().clean()
        if self.quantidade is not None and self.quantidade <= 0:
            raise ValidationError({"quantidade": "A quantidade do componente deve ser maior que zero."})
