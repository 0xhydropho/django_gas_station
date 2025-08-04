from django.contrib.gis.db import models
from django.contrib.gis.geos import Point

# Truckstop ID,Truckstop Name,Address,City,State,Rack ID,Retail Price,latitude,longitude
class GasStation(models.Model):
    opis_truckstop_id = models.IntegerField(null=False, blank=False)
    name = models.CharField(max_length=100, null=False, blank=False)
    address = models.CharField(max_length=100, null=False, blank=False)
    city = models.CharField(max_length=50, null=False, blank=False)
    state = models.CharField(max_length=3, null=False, blank=False)
    rack_id = models.IntegerField(null=False, blank=False)
    price = models.DecimalField(decimal_places=6, max_digits=7, null=False, blank=False)
    point = models.PointField(default=Point((0,0)), null=True, blank=True, srid=4326, geography=True)

    def __str__(self):
        return self.name