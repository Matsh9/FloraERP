from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("core", "0001_initial")]

    operations = [
        migrations.AddField(
            model_name="registroauditoria",
            name="metodo",
            field=models.CharField(blank=True, max_length=10),
        ),
        migrations.AddField(
            model_name="registroauditoria",
            name="caminho",
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.AddField(
            model_name="registroauditoria",
            name="endereco_ip",
            field=models.GenericIPAddressField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="registroauditoria",
            name="user_agent",
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.AddField(
            model_name="registroauditoria",
            name="status_http",
            field=models.PositiveSmallIntegerField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name="registroauditoria",
            name="criado_em",
            field=models.DateTimeField(auto_now_add=True, db_index=True),
        ),
    ]
