# FloraERP — Gestão Botânica

ERP web para floriculturas, desenvolvido com Django e interface em português brasileiro. O sistema reúne catálogo, estoque, compras, vendas, clientes, fornecedores, entregas e relatórios em um único painel.

## Funcionalidades

- **Catálogo:** produtos, categorias, kits e fichas botânicas.
- **Estoque:** lotes, validade, movimentações, perdas e alertas de estoque mínimo e vencimento.
- **Compras:** registro de compras de fornecedores e recebimento transacional com atualização de estoque.
- **Vendas e PDV:** vendas, pagamentos, pedidos personalizados, histórico e cancelamentos com rastreabilidade de lotes.
- **Clientes e fornecedores:** cadastro e consulta de contatos.
- **Entregas:** acompanhamento e transições de status.
- **Painel e relatórios:** indicadores operacionais e financeiros, relatórios gerenciais e exportação CSV.
- **Pesquisa global:** busca de produtos, clientes, fornecedores, pedidos e lotes.
- **Auditoria:** histórico de atividades do sistema, restrito a administradores.
- **Guia de cuidados:** prepara uma mensagem para abrir no WhatsApp.

## Requisitos

- Python 3.10 ou superior, compatível com Django 5.2.
- Dependências listadas em `requirements.txt`.
- SQLite para desenvolvimento ou um banco persistente configurado por `DATABASE_URL`.

Por padrão, o projeto usa SQLite no arquivo `db.sqlite3`. Para produção, configure um banco persistente, como PostgreSQL.

## Instalação local

No Windows PowerShell, na pasta do projeto:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py check
python manage.py migrate
```

Linux/macOS: crie o ambiente com `python -m venv .venv` e ative-o com `source .venv/bin/activate`; depois execute os demais comandos acima.

### Criar usuário e iniciar

No ambiente de demonstração preparado, use:

- **Usuário:** `ifsp`
- **Senha:** `Flor@1234`

Essas credenciais são somente para demonstração; altere a senha antes de qualquer uso real. Uma instalação nova não cria usuários automaticamente. Se a conta `ifsp` ainda não existir, crie-a como superusuário:

```powershell
python manage.py createsuperuser --username ifsp
```

Quando solicitado, informe `Flor@1234` como senha no ambiente de demonstração ou escolha uma senha forte e exclusiva para outro ambiente. O Django pode alertar sobre a segurança da senha.

Inicie o servidor local:

```powershell
python manage.py runserver
```

Abra <http://127.0.0.1:8000/>. A tela de login fica em `/accounts/login/` e a administração do Django em `/admin/`.

Para criar dados fictícios de produtos e clientes para testar a aplicação:

```powershell
python manage.py seed_demo
```

O comando `seed_demo` pode ser executado novamente sem duplicar os registros de demonstração, mas **não cria usuários**.

## Usuários e permissões

O administrador é o superusuário ou um usuário do grupo `Administrador`. Ações administrativas incluem gerenciar compras, alterar status de entregas e consultar relatórios e auditoria. Os demais usuários autenticados podem consultar os módulos conforme as permissões existentes.

## Testes

Execute a suíte de testes do projeto:

```bash
python manage.py test
```

Para verificar a configuração:

```bash
python manage.py check
```

## Configuração de produção

Configure as variáveis de ambiente:

- `DJANGO_SECRET_KEY`: segredo longo, aleatório e exclusivo do ambiente.
- `DJANGO_DEBUG=False`.
- `DJANGO_ALLOWED_HOSTS`: deve ser definida em produção com os hosts permitidos, separados por vírgula e sem esquema ou caminho.
- `DJANGO_CSRF_TRUSTED_ORIGINS`: origens confiáveis separadas por vírgula, incluindo `https://` quando aplicável.
- `DATABASE_URL`: URL do banco de produção. Se omitida, o sistema usa SQLite local.

Em produção, utilize HTTPS, banco persistente, servidor WSGI e servidor web para arquivos estáticos e mídia. Não utilize `runserver` em produção. Faça backup do banco antes de aplicar migrações e não publique `.env`, credenciais ou banco de produção no Git. O arquivo `.env.example` contém apenas valores de exemplo.

Consulte [docs/auditoria-validacoes-testes-implantacao.md](docs/auditoria-validacoes-testes-implantacao.md) para o procedimento detalhado de auditoria, validação, testes e implantação.

## Observações operacionais

- Compras pendentes não podem ser editadas: cancele e recrie a compra. Compras recebidas não têm estorno automático.
- O guia do WhatsApp prepara a mensagem, mas o envio é feito pelo usuário; não há envio automático pela API da Meta.
- Os alertas de validade incluem lotes vencidos e lotes com vencimento nos próximos 30 dias.
- A auditoria não deve armazenar senhas, tokens, dados de cartão ou conteúdo integral de formulários.

Para detalhes sobre as regras de estoque por lote e validade, consulte [docs/controle-de-lotes.md](docs/controle-de-lotes.md).
