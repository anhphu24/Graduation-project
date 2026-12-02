from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('recipes', '0002_recipestep_savedrecipe_recipe_category_tag_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='recipe',
            name='is_customer_approved',
            field=models.BooleanField(default=False),
        ),
    ]
