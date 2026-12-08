from django.db import migrations
from django.utils import timezone


def migrar_saldos_legados(apps, schema_editor):
    Produto = apps.get_model("catalog", "Produto")
    Lote = apps.get_model("inventory", "Lote")
    Movimentacao = apps.get_model("inventory", "MovimentacaoEstoque")
    banco = schema_editor.connection.alias
    hoje = timezone.localdate()
    for produto in Produto.objects.using(banco).all().iterator():
        saldo = produto.estoque or 0
        if saldo < 0:
            raise RuntimeError(
                f"Produto {produto.pk} possui estoque negativo ({saldo}); "
                "corrija o saldo antes de migrar para lotes."
            )
        if saldo > 0:
            codigo = f"LEGADO-{produto.pk}"
            if Lote.objects.using(banco).filter(
                produto_id=produto.pk,
                codigo=codigo,
            ).exists():
                continue
            observacao = (
                "Saldo existente convertido na implantação do controle por lotes. "
                "Data registrada é a data da conversão; validade histórica desconhecida."
            )
            lote = Lote.objects.using(banco).create(
                produto_id=produto.pk,
                codigo=codigo,
                quantidade_inicial=saldo,
                quantidade_disponivel=saldo,
                data_entrada=hoje,
                data_validade=None,
                custo_unitario=produto.custo_aquisicao or 0,
                observacao=observacao,
                legado=True,
            )
            Movimentacao.objects.using(banco).create(
                produto_id=produto.pk,
                lote_id=lote.pk,
                tipo="ajuste",
                quantidade=saldo,
                saldo_anterior=0,
                saldo_posterior=saldo,
                referencia="MIGRACAO-LOTES",
                observacao=observacao,
                usuario_id=None,
            )


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0005_produto_estoque_nao_negativo"),
        ("inventory", "0002_lotes_controle"),
    ]

    operations = [
        migrations.RunPython(migrar_saldos_legados, migrations.RunPython.noop),
    ]
