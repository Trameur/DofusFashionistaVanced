from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('chardata', '0056_human_split_and_active_visitor'),
    ]

    operations = [
        migrations.AddField(
            model_name='useralias',
            name='preferences',
            field=models.JSONField(blank=True, default=dict),
        ),
    ]
