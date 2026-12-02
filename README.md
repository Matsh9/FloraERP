# FloraERP — Gestão Botânica

ERP web para floriculturas, desenvolvido com Django e interface em português brasileiro.

## Requisitos

- Python compatível com Django 5.2.
- Dependências listadas em `requirements.txt`.
- SQLite para desenvolvimento ou banco persistente configurado por `DATABASE_URL`.

## Instalação local

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py check
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Linux/macOS: ative o ambiente com `source .venv/bin/activate`.

## Testes

```bash
python manage.py test
```

## Configuração de produção

Defina `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=False`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS` e `DATABASE_URL`. Em produção, utilize banco persistente, HTTPS, servidor WSGI e servidor web para arquivos estáticos e mídia. Não utilize `runserver` em produção.

Consulte [`docs/auditoria-validacoes-testes-implantacao.md`](docs/auditoria-validacoes-testes-implantacao.md) para o procedimento detalhado de auditoria, validação, testes, implantação e atualização.

## Perfis e permissões

O administrador é o superusuário ou um usuário do grupo `Administrador`. Os demais usuários autenticados podem consultar os módulos conforme as permissões existentes. A tela de auditoria é restrita a administradores.

## Módulos e funcionalidades preservados

- Catálogo de produtos, categorias, kits e fichas botânicas.
- Clientes e fornecedores.
- Compras pendentes; recebimento transacional que cria lotes e atualiza o estoque.
- Estoque, lotes, validade, alertas, perdas e movimentações.
- Vendas/PDV, pedidos personalizados, pagamentos, cancelamentos e rastreabilidade de lotes.
- Entregas e transições de status.
- Relatórios, dashboard e pesquisa global.
- Guia de cuidados preparado para abertura no WhatsApp.
- Histórico de status dos pedidos e novos registros de auditoria do sistema.

## Observações operacionais

- Compras pendentes não podem ser editadas: cancele e recrie a compra. Compras recebidas não têm estorno automático.
- Para usar o guia do WhatsApp, preencha a ficha botânica dos produtos e informe um telefone válido no cadastro do cliente. O usuário confirma e envia a mensagem no WhatsApp.
- O envio automático pelo WhatsApp não está disponível; exigiria integração com a API oficial da Meta.
- Faça backup do banco antes de aplicar migrações em ambientes com dados reais.
