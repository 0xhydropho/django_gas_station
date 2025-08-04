from django.db import migrations
from geoapp.models import GasStation
from django.contrib.gis.geos import Point
from django.conf import settings
import os

import pandas as pd

def populate_data(apps, *arg, **kwargs):

    if not GasStation.objects.exists(): # Check to prevent re-population
        base_dir = settings.BASE_DIR
        file_path = os.path.join(base_dir, '../data/fuel-prices-for-be-assessment-cleaned.csv')
        df = pd.read_csv(file_path)
        
        if df is not None:
            for i, data in df.iterrows():
                
                opis_truckstop_id = data["OPIS Truckstop ID"]
                name = data['Truckstop Name']
                address = data['Address']
                city = data['City']
                state = data['State']
                rack_id = data['Rack ID']
                price = data['Retail Price']
                longitude = data['longitude']
                latitude = data['latitude']
                location = (longitude, latitude)
                point = Point(location)


                GasStation.objects.create(opis_truckstop_id=opis_truckstop_id, name=name, address=address, city=city, state=state, rack_id=rack_id, price=price, point=point)

class Migration(migrations.Migration):

    dependencies = [
        ('geoapp', '0004_alter_gasstation_point'),
    ]

    operations = [
        migrations.RunPython(populate_data),
    ]