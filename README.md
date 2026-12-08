<div align="center">

# FloraERP

**Sistema de gestão para floricultura**

Catálogo, estoque por lote, vendas, compras, fornecedores, clientes e entregas, com painel e relatórios.

![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-5.2-092E20?logo=django&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Neon-4169E1?logo=postgresql&logoColor=white)
![Vercel](https://img.shields.io/badge/Deploy-Vercel-000000?logo=vercel&logoColor=white)
![Status](https://img.shields.io/badge/Projeto-acad%C3%AAmico-2E7D32)

[Instalação](#instalação-local) · [Dados de demonstração](#dados-de-demonstração-seed) · [Credenciais](#credenciais-de-demonstração) · [Deploy](#deploy-vercel--neon)

</div>

---

> [!NOTE]
> Projeto de faculdade. As credenciais e os dados deste repositório são fictícios e destinados apenas a demonstração.

## Sumário

- [Capturas de tela](#capturas-de-tela)
- [Funcionalidades](#funcionalidades)
- [Tecnologias](#tecnologias)
- [Estrutura do projeto](#estrutura-do-projeto)
- [Instalação local](#instalação-local)
- [Configuração do banco de dados](#configuração-do-banco-de-dados)
- [Dados de demonstração (seed)](#dados-de-demonstração-seed)
- [Credenciais de demonstração](#credenciais-de-demonstração)
- [Perfis de acesso](#perfis-de-acesso)
- [Testes](#testes)
- [Deploy (Vercel + Neon)](#deploy-vercel--neon)
- [Problemas comuns](#problemas-comuns)
- [Documentação adicional](#documentação-adicional)
- [Autores](#autores)

## Capturas de tela

<!--
Para preencher: salve as imagens em docs/img/ (por exemplo dashboard.png, pdv.png,
estoque.png) e substitua este comentário pela tabela abaixo.

| Dashboard | PDV |
|---|---|
| ![Dashboard](docs/img/dashboard.png) | ![PDV](docs/img/pdv.png) |

| Lotes e alertas | Relatórios |
|---|---|
| ![Lotes](docs/img/estoque.png) | ![Relatórios](docs/img/relatorios.png) |
-->

_Em breve._

## Funcionalidades

| Módulo | O que faz |
|---|---|
| `catalog` | Produtos, categorias, fichas botânicas e kits |
| `inventory` | Estoque por lote, validade, movimentações, alertas de estoque mínimo e de vencimento, registro de perdas (murcho, quebrado, danificado) |
| `sales` | PDV, pedido personalizado, pagamentos (Pix, cartão, dinheiro e misto), descontos, comprovante, histórico de status, alocação de lotes por pedido, cancelamento com estorno de estoque e de pagamento |
| `reports` | Relatórios |
| `purchases` | Compras de fornecedores, recebimento que gera lotes, cancelamento |
| `suppliers` | Cadastro de fornecedores |
| `customers` | Cadastro de clientes |
| `deliveries` | Entregas (pendente, em rota, entregue) |
| `accounts` | Autenticação e contas de usuário |
| `core` | Perfis (Gerente e Funcionário), permissões, dashboard, relatórios, busca, personalização do `/admin/` e registro de auditoria das ações |

O estoque de cada produto é sempre a soma dos saldos dos seus lotes.

## Tecnologias

- Python 3.13
- Django 5.2
- PostgreSQL (Neon) em produção, via `psycopg` 3; SQLite em desenvolvimento local
- WhiteNoise (arquivos estáticos)
- django-cors-headers
- Vercel para hospedagem

## Estrutura do projeto

```
FloraERP/
├── manage.py
├── requirements.txt
├── .env.example              # variáveis de ambiente esperadas
├── .gitignore
├── config/                   # settings, urls, wsgi/asgi e páginas de erro
├── apps/
│   ├── accounts/             # contas de usuário
│   ├── catalog/              # produtos, categorias, fichas, kits
│   ├── core/                 # perfis, permissões, auditoria, admin, busca, seeds
│   │   └── management/commands/
│   │       └── seed_apresentacao.py
│   ├── customers/            # clientes
│   ├── deliveries/           # entregas
│   ├── inventory/            # lotes, movimentações e alertas
│   ├── purchases/            # compras
│   ├── reports/              # relatórios
│   ├── sales/                # vendas, PDV e pedido personalizado
│   └── suppliers/            # fornecedores
├── templates/                # HTML por app (base, admin, errors, registration…)
├── static/                   # css/ e js/
└── docs/                     # documentação técnica
```

Cada app segue o padrão Django: `models.py`, `views.py`, `urls.py`, `forms.py`, `admin.py` e `migrations/`. As regras de negócio de estoque, vendas, compras e relatórios ficam em `services.py`.

## Instalação local

Os comandos abaixo são para PowerShell (Windows).

```powershell
git clone https://github.com/Matsh9/FloraERP.git
cd FloraERP

python -m venv .venv
.venv\Scripts\Activate.ps1

pip install -r requirements.txt

python manage.py migrate
python manage.py seed_apresentacao
python manage.py createsuperuser
python manage.py runserver
```

Acesse `http://127.0.0.1:8000/`. O painel administrativo fica em `/admin/`.

Sem a variável `DATABASE_URL`, o sistema usa o arquivo local `db.sqlite3`.

## Configuração do banco de dados

O arquivo `.env.example` lista as variáveis de ambiente esperadas pelo projeto.

Para usar PostgreSQL (por exemplo, o Neon), defina `DATABASE_URL` antes de rodar qualquer comando.

PowerShell (use **aspas simples**; aspas duplas fazem o `$` da senha ser interpretado):

```powershell
$env:DATABASE_URL = 'postgresql://USUARIO:SENHA@HOST/BANCO?sslmode=require'
```

Bash:

```bash
export DATABASE_URL='postgresql://USUARIO:SENHA@HOST/BANCO?sslmode=require'
```

Regras:

- Nunca faça commit da string de conexão nem de arquivos `.env`. Ela contém a senha do banco.
- Senhas com `@ # / : % ?` precisam ser codificadas na URL (`%40 %23 %2F %3A %25 %3F`).
- A variável vale apenas para a janela do terminal em que foi definida.
- Rode `python manage.py migrate` antes de qualquer outro comando em um banco novo. Sem isso aparece o erro `relation "inventory_lote" does not exist`.

## Dados de demonstração (seed)

O comando `seed_apresentacao` popula o sistema usando os próprios serviços (estoque, vendas e compras), para que painel e relatórios fiquem coerentes.

```powershell
python manage.py seed_apresentacao
```

O que ele gera:

| Item | Quantidade |
|---|---|
| Produtos / categorias | 22 / 4 |
| Fichas botânicas / kits | 8 / 2 |
| Clientes / fornecedores | 12 / 4 |
| Pedidos (últimos 30 dias, 3 cancelados com estorno) | 51 |
| Compras (3 recebidas, 1 pendente, 1 cancelada) | 5 |
| Entregas | 11 |
| Produtos com estoque no mínimo ou abaixo | 3 |
| Lote vencido com saldo | 1 |
| Perdas registradas | 4 |

Observações:

- As datas são relativas ao dia da execução. Rode o seed no dia da apresentação ou perto dele.
- Os lotes de flores vencem em 8 a 13 dias. O alerta de vencimento desaparece depois disso. Para refazer, limpe os dados e rode o seed de novo.
- O comando recusa rodar se já existirem pedidos. A opção `--forcar` ignora a trava e duplica vendas.
- `--senha-gerente` define a senha do usuário `gerente`.
- No fim, o comando confere que o estoque de cada produto bate com a soma dos lotes.
- O seed roda em uma única transação: se falhar, nada é gravado.
- Contra um banco remoto, a duração depende da latência. Com ~144 ms por query, levou cerca de 15 minutos.

> [!WARNING]
> Não rode o seed em um banco com dados reais.

## Credenciais de demonstração

> [!CAUTION]
> Credenciais públicas, apenas para demonstração. Não reutilize essas senhas em nenhum outro sistema.

| Usuário | Senha | Perfil |
|---|---|---|
| `admin` | `1234` | Superusuário (acesso completo ao `/admin/`) |
| `gerente` | `Gerente@1234` | Gerente |
| `roberto` | `Roberto@1234` | Funcionário |
| `ana` | `Ana@12345` | Funcionário |

Observações:

- Os usuários `gerente`, `roberto` e `ana` são criados pelo seed. O `admin` é criado manualmente com `python manage.py createsuperuser`.
- A senha `1234` não passa na validação padrão do Django. Ao criar, responda `y` na pergunta `Bypass password validation and create user anyway?`.
- Essas credenciais são públicas e só servem para demonstração. Não reutilize essas senhas em nenhum outro sistema.

## Perfis de acesso

| Perfil | Acesso |
|---|---|
| Superusuário | Todo o `/admin/` |
| Gerente | Operação completa do sistema; no `/admin/`, apenas usuários e perfis |
| Funcionário | Operação do dia a dia, conforme as permissões do grupo |

Os grupos Gerente e Funcionário são criados pela migration `core.0004_criar_grupos_gerente_funcionario`.

## Testes

```powershell
python manage.py test
```

Há testes em `apps/core` (admin, layout, perfis, integração e seed) e em `apps/deliveries`.

## Deploy (Vercel + Neon)

1. Crie o banco no Neon e copie a connection string.
2. Defina `DATABASE_URL` em **Settings → Environment Variables** do projeto na Vercel.
3. Aplique as migrations a partir da sua máquina, apontando `DATABASE_URL` para o banco do Neon:
   ```powershell
   python manage.py migrate
   python manage.py seed_apresentacao
   python manage.py createsuperuser
   ```
4. Faça `git push` e aguarde o deploy.
5. Alterar uma variável de ambiente na Vercel só tem efeito após um novo deploy.

Os dados ficam no banco, então o seed não depende de deploy. Mudanças de código dependem.

## Problemas comuns

| Sintoma | Causa | Solução |
|---|---|---|
| `fe_sendauth: no password supplied` | `$` na senha interpretado pelo PowerShell | Use aspas simples na `DATABASE_URL` |
| `relation "inventory_lote" does not exist` | Migrations não aplicadas | Rode `python manage.py migrate` |
| `Já existem pedidos neste banco` | Seed já rodou ou há pedidos de teste | Limpe os dados ou use um banco vazio (evite `--forcar`) |
| Seed lento | Latência até o banco remoto | Aguarde; não interrompa, pois a transação é descartada |
| Alertas de vencimento sumiram | Lotes do seed venceram | Limpe os dados e rode o seed de novo |

## Documentação adicional

| Arquivo | Assunto |
|---|---|
| [`docs/controle-de-lotes.md`](docs/controle-de-lotes.md) | Controle de estoque por lotes |
| [`docs/auditoria-validacoes-testes-implantacao.md`](docs/auditoria-validacoes-testes-implantacao.md) | Auditoria, validações, testes e implantação |

## Autores

Desenvolvido por Matsh9 como trabalho de faculdade.

<!-- Se desejar, acrescente: curso, disciplina, instituição, professor e ano. -->
