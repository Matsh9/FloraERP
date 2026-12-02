from django.urls import path
from . import views
urlpatterns=[
    path("personalizados/novo/", views.pedido_personalizado, name="pedido_personalizado_novo"),
    path("pdv/",views.pdv,name="vendas_pdv"),
    path("",views.historico,name="vendas_historico"),
    path("<int:pk>/",views.detalhe,name="venda_detalhe"),
    path("<int:pk>/guia-whatsapp/",views.guia_whatsapp,name="venda_guia_whatsapp"),
    path("<int:pk>/pagamento/",views.pagamento,name="venda_pagamento"),
    path("<int:pk>/comprovante/",views.comprovante,name="venda_comprovante"),
    path("<int:pk>/cancelar/",views.cancelar,name="venda_cancelar"),
]
