from contextvars import ContextVar


evento_auditoria_na_requisicao = ContextVar("evento_auditoria_na_requisicao", default=False)
