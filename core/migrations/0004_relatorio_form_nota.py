import django.core.validators
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0003_acoes_senha'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='relatorio',
            name='arquivo',
        ),
        migrations.RemoveField(
            model_name='relatorio',
            name='corpo',
        ),
        migrations.RemoveField(
            model_name='relatorio',
            name='titulo',
        ),
        migrations.AddField(
            model_name='relatorio',
            name='form',
            field=models.JSONField(default=dict, verbose_name='Formulário'),
        ),
        migrations.AddField(
            model_name='historicoavaliacaorelatorio',
            name='nota',
            field=models.PositiveSmallIntegerField(
                default=5,
                validators=[
                    django.core.validators.MinValueValidator(1),
                    django.core.validators.MaxValueValidator(10),
                ],
                verbose_name='Nota',
            ),
            preserve_default=False,
        ),
    ]
