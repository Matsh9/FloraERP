from django.conf import settings
from django.db import models

from apps.core.audit_context import evento_auditoria_na_requisicao


class RegistroAuditoria(models.Model):
    """Registro append-only das operações relevantes realizadas no ERP."""

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    acao = models.CharField(max_length=100)
    entidade = models.CharField(max_length=100, blank=True)
    entidade_id = models.CharField(max_length=64, blank=True)
    detalhes = models.TextField(blank=True)
    metodo = models.CharField(max_length=10, blank=True)
    caminho = models.CharField(max_length=255, blank=True)
    endereco_ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)
    status_http = models.PositiveSmallIntegerField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-criado_em", "-pk"]
        verbose_name = "registro de auditoria"
        verbose_name_plural = "registros de auditoria"

    def save(self, *args, **kwargs):
        criando = self._state.adding
        super().save(*args, **kwargs)
        if criando:
            evento_auditoria_na_requisicao.set(True)

    def __str__(self):
        return f"{self.acao} — {self.criado_em:%d/%m/%Y %H:%M}"
