from django import forms
from django.forms import BaseInlineFormSet, inlineformset_factory
from django.utils import timezone

from apps.catalog.models import Produto
from apps.suppliers.models import Fornecedor

from .models import Compra, ItemCompra


class CompraForm(forms.ModelForm):
    class Meta:
        model = Compra
        fields = ["fornecedor", "numero_documento", "data_compra", "observacao"]
        widgets = {"data_compra": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"), "observacao": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["fornecedor"].queryset = Fornecedor.objects.filter(ativo=True)


class ItemCompraForm(forms.ModelForm):
    class Meta:
        model = ItemCompra
        fields = ["produto", "quantidade", "custo_unitario", "codigo_lote", "data_validade"]
        widgets = {"data_validade": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["produto"].queryset = Produto.objects.filter(ativo=True).order_by("nome")

    def clean_data_validade(self):
        data_validade = self.cleaned_data.get("data_validade")
        if data_validade and data_validade < timezone.localdate():
            raise forms.ValidationError("A validade não pode ser anterior a hoje.")
        return data_validade


class BaseItemFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        vistos = set()
        for form in self.forms:
            if not getattr(form, "cleaned_data", None) or form.cleaned_data.get("DELETE"):
                continue
            chave = (form.cleaned_data.get("produto"), (form.cleaned_data.get("codigo_lote") or "").strip().lower())
            if chave in vistos:
                raise forms.ValidationError("Produto e código de lote repetidos na mesma compra.")
            vistos.add(chave)


ItemFormSet = inlineformset_factory(
    Compra, ItemCompra, form=ItemCompraForm, formset=BaseItemFormSet,
    extra=5, can_delete=False, min_num=1, validate_min=True,
)
