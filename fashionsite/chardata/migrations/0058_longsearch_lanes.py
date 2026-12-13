from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('chardata', '0057_useralias_preferences'),
    ]

    operations = [
        migrations.AddField(
            model_name='longsearch',
            name='lane',
            field=models.IntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='longsearch',
            name='tries',
            field=models.IntegerField(db_default=0, default=0),
        ),
        migrations.AddField(
            model_name='longsearch',
            name='kind',
            field=models.CharField(db_default='solve', default='solve', max_length=10),
        ),
        migrations.AddField(
            model_name='longsearch',
            name='args',
            field=models.TextField(blank=True, db_default='', default=''),
        ),
        migrations.AddField(
            model_name='longsearch',
            name='extended',
            field=models.BooleanField(db_default=False, default=False),
        ),
    ]
