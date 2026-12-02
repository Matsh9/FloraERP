# FloraERP

ERP web para floriculturas, desenvolvido com Django. Interface em português brasileiro.

## Requisitos
- Python e as dependências listadas em `requirements.txt`.

## Instalação

```sh
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Para carregar dados de demonstração, execute opcionalmente:

```sh
python manage.py seed_demo
```

## Testes

```sh
python manage.py test
```

## Perfis e permissões
O administrador é o superusuário ou um usuário do grupo `Administrador`; pode criar, receber e cancelar compras. Os demais usuários logados podem apenas consultar compras.

## Módulos incluídos
- Catálogo de produtos e fichas botânicas.
- Estoque e controle de lotes.
- Alertas de estoque mínimo e de lotes vencidos ou com vencimento em até 30 dias.
- Vendas e frente de caixa (PDV).
- Cadastro de clientes.
- Cadastro de fornecedores.
- Compras pendentes; o recebimento cria lotes e atualiza o estoque de forma tudo ou nada.
- Entregas com lista filtrável, detalhe e transições de status pendente, em rota, entregue ou cancelada; somente administradores alteram o status.
- Pedidos com histórico e linha do tempo de status; cancelamento com motivo obrigatório e estorno de estoque por lote e de pagamentos, permitido somente a administradores.
- Relatórios para administradores: vendas no período, produtos mais vendidos, estoque e compras por fornecedor, com exportação CSV.
- Dashboard com indicadores de vendas, pedidos por status, entregas, estoque e validade; valores financeiros são exibidos somente para administradores.
- Pesquisa global de produtos, clientes, fornecedores, pedidos e lotes, com link para busca na web.
- Indicador “Alertas” no topo da tela.
- Guia de cuidados que abre o WhatsApp com a mensagem pronta; o usuário faz o envio.

## Observações importantes
- Para usar o guia do WhatsApp, preencha a ficha botânica dos produtos em `Admin > Catalog > Fichas botânicas`, informe um telefone válido no cadastro do cliente e conclua a venda. Telefones brasileiros recebem o código `55`; o prefixo `+` indica um número internacional.
- O envio automático pelo WhatsApp não está disponível; exigiria a API oficial da Meta.
- Compras pendentes não podem ser editadas: cancele e recrie a compra. Compras recebidas não têm estorno.
