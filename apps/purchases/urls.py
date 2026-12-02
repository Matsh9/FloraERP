from django.urls import path

from . import views


urlpatterns = [
    path("", views.lista, name="compras_lista"),
    path("nova/", views.criar, name="compra_criar"),
    path("<int:pk>/", views.detalhe, name="compra_detalhe"),
    path("<int:pk>/receber/", views.receber, name="compra_receber"),
    path("<int:pk>/cancelar/", views.cancelar, name="compra_cancelar"),
]
