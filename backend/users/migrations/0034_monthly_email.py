from django.db import migrations, models


class Migration(migrations.Migration):
    """
    The monthly email (ROADMAP 9.14). The accounts that exist already got the site's emails: on (with
    no date: they never ticked a box). From now on: off unless ticked at sign-up.
    """

    dependencies = [("users", "0033_title_section_scout_anime")]

    operations = [
        migrations.AddField(
            model_name="user", name="monthly_email", field=models.BooleanField(default=True),
        ),
        migrations.AlterField(
            model_name="user", name="monthly_email", field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="user", name="monthly_email_changed_at", field=models.DateTimeField(blank=True, null=True),
        ),
    ]
