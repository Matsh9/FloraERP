import re

from django.core.exceptions import ValidationError
from django.core.validators import EmailValidator, URLValidator
from django.db import models


class Fornecedor(models.Model):
    razao_social = models.CharField("Razão social", max_length=180)
    nome_fantasia = models.CharField("Nome fantasia", max_length=180, blank=True)
    cnpj = models.CharField("CNPJ", max_length=18, blank=True, db_index=True)
    inscricao_estadual = models.CharField("Inscrição estadual", max_length=30, blank=True)
    contato = models.CharField("Pessoa de contato", max_length=120, blank=True)
    telefone = models.CharField("Telefone", max_length=24, blank=True)
    whatsapp = models.CharField("WhatsApp", max_length=24, blank=True)
    email = models.CharField("E-mail", max_length=254, blank=True)
    site = models.CharField("Site", max_length=200, blank=True)
    endereco = models.CharField("Endereço", max_length=180, blank=True)
    numero = models.CharField("Número", max_length=20, blank=True)
    complemento = models.CharField("Complemento", max_length=100, blank=True)
    bairro = models.CharField("Bairro", max_length=100, blank=True)
    cidade = models.CharField("Cidade", max_length=100, blank=True)
    estado = models.CharField("Estado", max_length=2, blank=True)
    cep = models.CharField("CEP", max_length=9, blank=True)
    observacoes = models.TextField("Observações", blank=True)
    ativo = models.BooleanField("Ativo", default=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["razao_social"]
        verbose_name = "fornecedor"
        verbose_name_plural = "fornecedores"

    def __str__(self):
        return self.nome_fantasia or self.razao_social

    def clean(self):
        super().clean()
        self.razao_social = (self.razao_social or "").strip()
        self.cnpj = re.sub(r"\D", "", self.cnpj or "")
        self.estado = (self.estado or "").strip().upper()
        erros = {}
        if not self.razao_social:
            erros["razao_social"] = "Informe a razão social do fornecedor."
        if self.email:
            try:
                EmailValidator()(self.email.strip())
            except ValidationError:
                erros["email"] = "Informe um endereço de e-mail válido."
        if self.site:
            try:
                URLValidator()(self.site.strip())
            except ValidationError:
                erros["site"] = "Informe uma URL válida, incluindo http:// ou https://."
        if self.cnpj:
            if len(self.cnpj) != 14 or self.cnpj == self.cnpj[0] * 14:
                erros["cnpj"] = "Informe um CNPJ válido com 14 dígitos."
            else:
                numeros = [int(d) for d in self.cnpj]
                pesos1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
                soma = sum(n * p for n, p in zip(numeros[:12], pesos1))
                digito1 = 0 if soma % 11 < 2 else 11 - soma % 11
                pesos2 = [6] + pesos1
                soma = sum(n * p for n, p in zip(numeros[:13], pesos2))
                digito2 = 0 if soma % 11 < 2 else 11 - soma % 11
                if numeros[12:] != [digito1, digito2]:
                    erros["cnpj"] = "O CNPJ informado não é válido."
        if self.estado and len(self.estado) != 2:
            erros["estado"] = "Informe a sigla do estado com duas letras."
        if erros:
            raise ValidationError(erros)
