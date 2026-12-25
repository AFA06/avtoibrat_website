from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("avto", "0067_consult_telegram_delivery"),
    ]

    operations = [
        migrations.AlterField(
            model_name="consultrequest",
            name="phone",
            field=models.CharField(blank=True, max_length=20, verbose_name="Telefon"),
        ),
        migrations.AddField(
            model_name="consultrequest",
            name="telegram_username",
            field=models.CharField(blank=True, db_default="", max_length=32, verbose_name="Telegram"),
        ),
    ]
