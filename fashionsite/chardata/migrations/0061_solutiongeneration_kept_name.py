from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('chardata', '0060_longsearch_threads'),
    ]

    operations = [
        migrations.AddField(
            model_name='solutiongeneration',
            name='kept',
            field=models.BooleanField(db_default=False, default=False),
        ),
        migrations.AddField(
            model_name='solutiongeneration',
            name='name',
            field=models.CharField(blank=True, db_default='', default='', max_length=60),
        ),
    ]
