from django.db import migrations


def criar_grupos(apps, schema_editor):
    grupo = apps.get_model("auth", "Group")
    grupo.objects.get_or_create(name="Gerente")
    grupo.objects.get_or_create(name="Funcionário")


class Migration(migrations.Migration):
    dependencies = [
        ("auth", "0012_alter_user_first_name_max_length"),
        ("core", "0003_alter_registroauditoria_options"),
    ]

    operations = [
        migrations.RunPython(criar_grupos, migrations.RunPython.noop),
    ]
