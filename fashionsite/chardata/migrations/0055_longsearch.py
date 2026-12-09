from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('chardata', '0054_usagehit_adminsnapshot'),
    ]

    operations = [
        migrations.CreateModel(
            name='LongSearchLease',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('holder', models.CharField(max_length=64)),
                ('beat', models.DateTimeField()),
            ],
        ),
        migrations.CreateModel(
            name='LongSearch',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('level', models.CharField(max_length=10)),
                ('scale', models.IntegerField()),
                ('visitor', models.CharField(db_index=True, max_length=190)),
                ('address', models.CharField(blank=True, default='', max_length=64)),
                ('state', models.CharField(db_index=True, default='queued', max_length=10)),
                ('created', models.DateTimeField(db_index=True)),
                ('seen', models.DateTimeField()),
                ('started', models.DateTimeField(blank=True, null=True)),
                ('beat', models.DateTimeField(blank=True, null=True)),
                ('finished', models.DateTimeField(blank=True, null=True)),
                ('failure', models.TextField(blank=True, default='')),
                ('char', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to='chardata.char')),
            ],
        ),
    ]
