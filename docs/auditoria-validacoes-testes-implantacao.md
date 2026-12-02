# Auditoria, validações, testes e implantação — FloraERP

## CAIOX-112 — Histórico de atividades e auditoria

O módulo `apps.core` mantém os registros em `RegistroAuditoria`.

- Eventos de negócio já detalhados continuam sendo gravados pelos serviços e módulos (recebimento/cancelamento de compras, entrada e baixa de lotes, vendas e cancelamentos, entre outros).
- `AuditoriaRequisicaoMiddleware` complementa o histórico para operações autenticadas por `POST`, `PUT`, `PATCH` e `DELETE` que as views marcam como concluídas e que não tenham produzido um evento de negócio específico.
- O registro contém usuário (quando autenticado), ação, entidade, identificador, detalhes, método HTTP, caminho, IP quando válido, agente do navegador, status HTTP e data/hora.
- O middleware evita duplicar eventos quando a própria operação já gravou auditoria detalhada. Também registra operações administrativas e eventos de autenticação/encerramento de sessão, sem capturar senhas ou conteúdo de formulários. Requisições rejeitadas por validação não são marcadas como operações concluídas.
- A tela `Auditoria` está disponível no menu lateral e é restrita a superusuários e integrantes do grupo `Administrador`.
- A listagem oferece busca, filtros por ação, intervalo de datas e ID de usuário, além de paginação.

A auditoria é voltada à rastreabilidade operacional. Não armazene senhas, tokens, dados de cartão ou conteúdo integral de formulários nos campos de detalhe.

## CAIOX-113 — Validações e tratamento de erros

- Produtos, categorias, kits e componentes de kits validam campos essenciais e valores monetários/quantidades.
- Fornecedores validam razão social, e-mail, URL, CNPJ (dígitos verificadores) e UF; os valores de CNPJ e UF são normalizados.
- As validações existentes de CPF, lote, validade, saldo, FEFO, compra, entrega e transição de status foram mantidas.
- Serviços de venda convertem valores decimais com validação explícita, rejeitando valores ausentes, não numéricos, não finitos, negativos quando não permitidos e com mais de duas casas decimais.
- As páginas HTTP 400, 403, 404 e 500 possuem respostas amigáveis quando `DEBUG=False`.
- Os erros de requisição e de segurança são encaminhados ao logger `django.request` e `django.security`.

As regras críticas de estoque continuam concentradas nos serviços transacionais; a validação de formulário não substitui as verificações no servidor.

## CAIOX-114 — Testes de integração

Foram adicionados testes cobrindo:

1. Compra recebida → criação de lote → venda com alocação rastreável → cancelamento → estorno ao lote original.
2. Rejeição de desconto não numérico sem criação de itens nem alteração do estoque.
3. Auditoria automática de uma operação mutável que não possui evento de negócio específico.
4. Restrição de acesso à tela de auditoria para usuários que não são administradores.

A suíte existente de catálogo, compras, vendas, entregas, estoque, lotes, relatórios e demais módulos deve ser executada junto com os novos testes.

```bash
python manage.py test
```

## CAIOX-115 — Preparação e implantação

### Ambiente local

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux/macOS:
source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py check
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

### Variáveis de ambiente

Configure pelo menos:

- `DJANGO_SECRET_KEY`: segredo longo, aleatório e exclusivo do ambiente.
- `DJANGO_DEBUG=False` em produção.
- `DJANGO_ALLOWED_HOSTS`: hosts separados por vírgula, sem esquema ou caminho.
- `DJANGO_CSRF_TRUSTED_ORIGINS`: origens confiáveis separadas por vírgula, incluindo `https://` quando aplicável.
- `DATABASE_URL`: URL do banco de produção. Se omitida, o projeto usa SQLite local.

Nunca publique `.env`, credenciais ou o banco de produção no Git. O `.env.example` contém somente nomes e valores de exemplo.

### Publicação em servidor Linux

1. Provisionar Python compatível, banco de dados persistente, domínio e HTTPS.
2. Fazer checkout do código e instalar `requirements.txt` em ambiente virtual.
3. Configurar as variáveis de ambiente acima e validar `DJANGO_ALLOWED_HOSTS`/CSRF.
4. Fazer backup do banco antes de aplicar migrações.
5. Executar `python manage.py check --deploy` e corrigir todos os avisos aplicáveis ao provedor.
6. Executar `python manage.py migrate` e `python manage.py collectstatic --noinput`.
7. Servir `config.wsgi:application` com o servidor WSGI recomendado pelo provedor e colocar proxy HTTPS à frente. Não utilizar `runserver` em produção.
8. Configurar o servidor web para servir `STATIC_ROOT` e `MEDIA_ROOT`, e garantir armazenamento persistente para uploads.
9. Criar/confirmar o superusuário, testar login, permissões, venda, compra/recebimento, lotes, entregas e auditoria.
10. Configurar backups automáticos, retenção, monitoramento de erros e procedimento de restauração.

### Rotina de atualização

Antes de cada publicação: backup, atualização do código, instalação de dependências, `check --deploy`, migrações, `collectstatic`, testes e reinício do processo WSGI. Em caso de falha, restaurar o backup e a versão anterior do código conforme o procedimento operacional do ambiente.

### Limites conhecidos

- O projeto não inclui provedor de e-mail transacional, armazenamento externo de mídia, monitoramento externo ou pipeline CI/CD; esses serviços devem ser configurados conforme o ambiente de hospedagem.
- A tela de auditoria é de consulta e não oferece exclusão/edição dos registros pela interface.
