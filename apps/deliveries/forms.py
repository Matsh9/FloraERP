from django import forms
from django.db.models import Q
from apps.core.permissions import pedidos_visiveis
from .models import Entrega
class EntregaForm(forms.ModelForm):
    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        pedidos = pedidos_visiveis(user)
        if self.instance.pk:
            pedidos = pedidos.filter(Q(entrega__isnull=True) | Q(pk=self.instance.pedido_id))
        else:
            pedidos = pedidos.filter(entrega__isnull=True)
        self.fields["pedido"].queryset = pedidos

    class Meta:
        model=Entrega
        fields=["pedido","cliente","telefone","cpf","endereco","numero","complemento","bairro","cidade","estado","cep","data_entrega","horario_entrega","observacoes","responsavel","status"]
        widgets={"data_entrega":forms.DateInput(attrs={"type":"date"}),"horario_entrega":forms.TimeInput(attrs={"type":"time"}),"observacoes":forms.Textarea(attrs={"rows":3})}
