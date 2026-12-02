from django.urls import path
from . import views
from . import views_audit
urlpatterns=[path("",views.dashboard,name="dashboard"),path("pesquisa/",views.pesquisa_global,name="pesquisa_global"),path("auditoria/",views_audit.historico_auditoria,name="historico_auditoria")]
